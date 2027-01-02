# -*- coding: utf-8 -*-

import os
import os.path

here = os.path.abspath(os.path.dirname(__file__))
base = os.path.abspath(os.path.join(here, ".."))

DEBUG = True
SECRET_KEY = "skylines"

# Logged-out browsers keep a valid access token until it expires (stateless JWS).
OAUTH2_PROVIDER_TOKEN_EXPIRES_IN = 900

SMTP_SERVER = "localhost"
EMAIL_FROM = "SkyLines <no-reply@skylines.aero>"

# This should probably be changed for a multi-threaded production server
CACHE_TYPE = "simple"

# Max request body size (IGC uploads); larger bodies get a 413 from Flask.
# Keep in sync with request_body max_size in docker/Caddyfile.prod.
# Note: with Werkzeug 0.15.x, this only applies to requests with a
# Content-Length header — chunked transfer encoding bypasses this cap.
# The Caddy request_body limit is the authoritative cap for chunked bodies.
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MiB

SQLALCHEMY_DATABASE_URI = "postgresql:///skylines"
SQLALCHEMY_TRACK_MODIFICATIONS = False
SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 1800}

# Rolling retention window for live tracking fixes, in hours. Used by
# `manage.py tracking delete-old` (partition drop when tracking_fixes is
# time-partitioned, row delete otherwise).
TRACKING_RETENTION_HOURS = int(os.getenv("TRACKING_RETENTION_HOURS", "48"))

# Enable elevation lookups for tracking fixes. Set to False when the
# elevations table is empty (e.g. after a database migration, before SRTM
# data is re-imported). PostGIS raster functions have ~100-300ms per-call
# overhead even on empty tables, which blocks tracking fix ingest.
ELEVATIONS_ENABLED = os.getenv("ELEVATIONS_ENABLED", "true").lower() == "true"

# Retention window for user IP addresses (users.created_ip / users.login_ip),
# in days. `manage.py cleanup user-ips` nulls IPs whose reference timestamp
# (created / login_time) is older than this.
USER_IP_RETENTION_DAYS = int(os.getenv("USER_IP_RETENTION_DAYS", "90"))

# Number of reverse proxy hops to trust for X-Forwarded-For parsing.
# Counts the direct peer as hop 0. Production: Client → Apache → Caddy → Flask
# means TRUSTED_PROXY_HOPS=2 (trust Caddy as direct peer + Apache as first XFF
# entry; the client IP is the second XFF entry). Dev (Caddy only): 1.
# Set to 0 to disable ProxyFix entirely (e.g. direct exposure without proxy).
TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "2"))

# TTL for unverified user accounts before automated deletion.
# Default: 168 hours (7 days). Used by `manage.py cleanup unverified-accounts`.
UNVERIFIED_ACCOUNT_TTL_HOURS = int(os.getenv("UNVERIFIED_ACCOUNT_TTL_HOURS", "168"))

# Minimum seconds between verification email resend requests.
VERIFICATION_RESEND_INTERVAL_SECONDS = int(
    os.getenv("VERIFICATION_RESEND_INTERVAL_SECONDS", "3600")
)

# Retention period for activity-feed metadata (events + notifications).
# Default: 90 days. Used by `manage.py cleanup activity-feed`.
ACTIVITY_FEED_RETENTION_DAYS = int(os.getenv("ACTIVITY_FEED_RETENTION_DAYS", "90"))

ASSETS_LOAD_DIR = os.path.join(base, "skylines", "frontend", "static")

SKYLINES_FILES_PATH = os.path.join(base, "htdocs", "files")

SKYLINES_TEMPORARY_DIR = "/tmp"

# how many entries should a list have?
SKYLINES_LISTS_DISPLAY_LENGTH = 50

BROKER_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# limits for AnalyseFlight
SKYLINES_ANALYSIS_ITER = 10e6  # iteration limit, should be around 10e6 to 50e6
SKYLINES_ANALYSIS_MEMORY = 256  # approx memory limit in MB

# List of airspace types to check for infringements
SKYLINES_AIRSPACE_CHECK = (
    "RESTRICT",
    "DANGER",
    "PROHIBITED",
    "CTR",
    "CLASSA",
    "CLASSB",
    "CLASSC",
    "CLASSD",
    "NOGLIDER",
    "TMZ",
    "MATZ",
)
