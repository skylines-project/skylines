import os
import config

from flask import Flask


class SkyLines(Flask):
    def __init__(self, name="skylines", config_file=None, *args, **kw):
        # Create Flask instance
        super(SkyLines, self).__init__(name, *args, **kw)

        # Load default settings and from environment variable
        self.config.from_pyfile(config.DEFAULT_CONF_PATH)

        if "SKYLINES_CONFIG" in os.environ:
            self.config.from_pyfile(os.environ["SKYLINES_CONFIG"])

        if config_file:
            self.config.from_pyfile(config_file)

    def add_sqlalchemy(self):
        """Create and configure SQLAlchemy extension"""
        from skylines.database import db

        db.init_app(self)

    def add_cache(self):
        """Create and attach Cache extension"""
        from skylines.api.cache import cache

        cache.init_app(self)

    def add_logging_handlers(self):
        if self.debug:
            return

        import logging
        from logging import Formatter
        from logging.handlers import RotatingFileHandler

        # Set general log level
        self.logger.setLevel(logging.INFO)

        # Add log file handler (if configured)
        path = self.config.get("LOGFILE")
        if path:
            file_handler = RotatingFileHandler(path, "a", 10000, 4)
            file_handler.setLevel(logging.INFO)

            file_formatter = Formatter(
                "%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]"
            )
            file_handler.setFormatter(file_formatter)

            self.logger.addHandler(file_handler)

    def add_celery(self):
        from skylines.worker.celery import celery

        celery.init_app(self)

    def load_egm96(self):
        from skylines.lib.geoid import load_geoid

        load_geoid()


def _apply_proxy_fix(app):
    """Wrap app.wsgi_app with ProxyFix to trust X-Forwarded-For headers.

    Without this, request.remote_addr returns the Docker gateway IP
    instead of the original client IP when behind a reverse proxy.

    Configurable via TRUSTED_PROXY_HOPS (default: 2, 0 disables ProxyFix).
    Production chain: Client → Apache → Caddy → Flask = 2 trusted hops.
    """
    from werkzeug.middleware.proxy_fix import ProxyFix

    trusted_hops = app.config.get("TRUSTED_PROXY_HOPS", 2)
    if trusted_hops > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=trusted_hops, x_proto=1, x_host=1)
    return app


def create_app(*args, **kw):
    app = SkyLines(*args, **kw)
    app.add_sqlalchemy()
    return app


def create_http_app(*args, **kw):
    app = create_app(*args, **kw)

    app.add_logging_handlers()
    app.add_celery()

    return app


def create_frontend_app(*args, **kw):
    app = create_http_app("skylines.frontend", *args, **kw)

    import skylines.frontend.views

    skylines.frontend.views.register(app)

    return _apply_proxy_fix(app)


def create_api_app(*args, **kw):
    from skylines.api.oauth import oauth

    app = create_http_app("skylines.api", *args, **kw)
    app.config["JSON_SORT_KEYS"] = False

    app.load_egm96()
    app.add_cache()

    oauth.init_app(app)

    import skylines.api.views

    skylines.api.views.register(app)

    return _apply_proxy_fix(app)


def create_combined_app(*args, **kw):
    from werkzeug.wsgi import DispatcherMiddleware

    frontend = create_frontend_app(*args, **kw)
    api = create_api_app(*args, **kw)

    mounts = {"/api": api}

    # Each sub-app already has ProxyFix applied (from create_frontend_app /
    # create_api_app). DispatcherMiddleware routes by path, so each request
    # passes through exactly one ProxyFix — no double-processing.
    frontend.wsgi_app = DispatcherMiddleware(frontend.wsgi_app, mounts)

    return frontend


def create_celery_app(*args, **kw):
    app = create_app("skylines.worker", *args, **kw)
    app.add_celery()
    return app
