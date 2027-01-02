# Docker Production Deployment Guide

This guide covers deploying SkyLines in production using Docker Compose.

## Overview

SkyLines runs as a set of containerized services:

| Service | Purpose | Protocol | Port |
|---------|---------|----------|------|
| `api` | Flask web app (Ember SPA + REST API) | HTTP | 5000 (internal) |
| `worker` | Celery background tasks (flight analysis) | — | — |
| `tracking` | XCSoar live tracking server | UDP | 5597 |
| `mapserver` | MapServer WMS backend | HTTP | 8080 (internal) |
| `mapproxy` | Tile cache (fronts MapServer) | HTTP | 80 (internal) |
| `db` | PostgreSQL + PostGIS | TCP | 5432 (internal) |
| `redis` | Celery broker and cache | TCP | 6379 (internal) |
| `caddy` | Reverse proxy with TLS | TCP | 80, 443 |

## Prerequisites

- Linux server (Ubuntu 22.04+, Debian 11+, or similar)
- Docker Engine 24.0+ and Docker Compose v2.20+
- At least 2 GB RAM, 20 GB disk (more for elevation data)

### Install Docker

```bash
# Ubuntu/Debian
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Log out and back in for group changes to take effect
```

## Quick Start: From Zero to Running

This walkthrough brings up a working SkyLines instance from scratch.

### 1. Clone the repository

```bash
git clone https://github.com/skylines-project/skylines.git
cd skylines
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set the required values:

```bash
# Generate secrets (copy the output into .env)
echo "SECRET_KEY=$(openssl rand -hex 32)"
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)"
```

Minimal `.env` for local testing:

```ini
POSTGRES_PASSWORD=your-secure-password
SECRET_KEY=your-random-secret-key
SITE_ADDRESS=:80
```

### 3. Start services

**Option A: Pull pre-built images (recommended for production)**

Use a pinned image from the GitHub Container Registry:

```bash
# Pin to a specific build (recommended)
export SKYLINES_IMAGE=ghcr.io/skylines-project/skylines:sha-abc1234@sha256:...

# Or use the latest tag (less reproducible)
export SKYLINES_IMAGE=ghcr.io/skylines-project/skylines:latest

docker compose -f docker-compose.prod.yml up -d
```

**Option B: Build locally**

Leave `SKYLINES_IMAGE` unset or commented out in `.env`:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

### 4. Import essential data

The database starts empty. Import at minimum the airport database:

```bash
# Download Welt2000 airport database
curl -LO https://github.com/skylines-project/welt2000/raw/master/WELT2000.TXT

# Import airports
docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/WELT2000.TXT:/data/WELT2000.TXT:ro" \
  api python manage.py import welt2000 --commit /data/WELT2000.TXT
```

### 5. Verify deployment

```bash
# Check service status
docker compose -f docker-compose.prod.yml ps

# View logs
docker compose -f docker-compose.prod.yml logs -f

# Test the API
curl -A "test-agent" http://localhost/api/
```

Open <http://localhost/> in a browser to see the app.

## Configuration Reference

### Required Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `POSTGRES_PASSWORD` | Database password | `openssl rand -hex 16` |
| `SECRET_KEY` | Signs OAuth2 access tokens (see below) | `openssl rand -hex 32` |
| `MAPSERVER_PGPASSWORD` | Password for the read-only MapServer DB role | `openssl rand -hex 16` |

#### About `SECRET_KEY`

`SECRET_KEY` signs the JWS (JSON Web Signature) OAuth2 access tokens. These
tokens are stateless and verified by signature — they are **not** stored in
the database. Access tokens last 15 minutes and are renewed with the refresh
token.

A password change or password reset revokes that user's sessions: it bumps
`users.token_version` (so older access tokens are rejected) and deletes their
refresh-token rows from the `token` table.

**Rotating `SECRET_KEY`:**
- Immediately invalidates all existing access tokens (users must re-login)
- Does **not** revoke refresh tokens (stored in the database)
- To sign out everyone, rotate `SECRET_KEY` and truncate the `token` table

### Optional Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SITE_ADDRESS` | `:80` | Caddy listen address (see [TLS Configuration](#tls-configuration)) |
| `CORS_ORIGINS` | (empty) | Allowed CORS origins, comma-separated (e.g., `https://app.example.com`) |
| `SKYLINES_IMAGE` | (build locally) | Docker image to use (see [Using Pre-built Images](#using-pre-built-images)) |
| `POSTGRES_USER` | `skylines` | Database username |
| `POSTGRES_DB` | `skylines` | Database name |
| `GUNICORN_WORKERS` | `4` | API worker processes |
| `SMTP_SERVER` | `localhost` | SMTP server hostname (see [SMTP Configuration](#smtp-configuration)) |
| `EMAIL_FROM` | `SkyLines <no-reply@skylines.aero>` | Email sender address |
| `HTTP_PORT` | `80` | HTTP port |
| `HTTPS_PORT` | `443` | HTTPS port |
| `TRACKING_PORT` | `5597` | UDP tracking port |
| `TRACKING_RETENTION_HOURS` | `48` | Rolling retention window for live tracking fixes |

### Using Pre-built Images

The `SKYLINES_IMAGE` variable controls which Docker image to use:

```bash
# Use a pinned digest for reproducibility (recommended)
SKYLINES_IMAGE=ghcr.io/skylines-project/skylines:sha-abc1234@sha256:0123456789abcdef...

# Use a tag (less reproducible but simpler)
SKYLINES_IMAGE=ghcr.io/skylines-project/skylines:latest

# Leave unset to build from local Dockerfile
# SKYLINES_IMAGE=
```

Find available images at:
<https://github.com/skylines-project/skylines/pkgs/container/skylines>

## Container Security

The production compose file (`docker-compose.prod.yml`) runs containers with
hardened settings:

| Setting | Value | Purpose |
|---------|-------|---------|
| `read_only: true` | Filesystem is read-only | Prevents runtime modifications |
| `user: 10001:10001` | Non-root user | Principle of least privilege |
| `cap_drop: [ALL]` | No Linux capabilities | Minimal permissions |
| `no-new-privileges` | Cannot gain privileges | Blocks privilege escalation |

### Host Bind-Mount Permissions

`docker-compose.prod.yml` requires `SKYLINES_FILES_DIR` and bind-mounts the
`files_data` volume from that host path. Production uses `/srv/skylines/files`.
QA and other stacks must point it at their own directory. The directory must
exist and be owned by UID/GID `10001:10001` before the first
`docker compose up`:

```bash
# Create directories with correct ownership
sudo mkdir -p /srv/skylines/{files,mapproxy_cache}
sudo chown -R 10001:10001 /srv/skylines/files
```

The `mapproxy_cache` directory (named volume or bind mount) does not need
manual ownership setup; the one-shot `mapproxy-init` service sets it to
`100:101` on every `docker compose up`.

For other host bind-mounts (for example `mapproxy_cache`), modify your compose
override or `.env`:

```yaml
# docker-compose.override.yml
services:
  mapproxy-init:
    volumes:
      - /srv/skylines/mapproxy_cache:/mapproxy/config/cache_data
  mapproxy:
    volumes:
      - /srv/skylines/mapproxy_cache:/mapproxy/config/cache_data
```

## TLS Configuration

Caddy's behavior is controlled by `SITE_ADDRESS`:

| `SITE_ADDRESS` value | Behavior |
|---------------------|----------|
| `:80` (default) | Plain HTTP; use with external TLS proxy |
| `skylines.aero` | Automatic Let's Encrypt certificates |
| `localhost` | Plain HTTP for local development |

### External TLS Termination (Default)

Use the default settings when an external proxy (nginx, AWS ALB, Cloudflare)
handles TLS:

```ini
SITE_ADDRESS=:80
```

Configure your proxy to:
- Terminate TLS and forward HTTP to port 80
- Pass the original `Host` header (Apache: `ProxyPreserveHost On`), because the flights widget uses it in its links
- Forward UDP 5597 for live tracking (if using a network load balancer)

### Automatic TLS via Caddy

For Caddy to obtain Let's Encrypt certificates directly:

```ini
SITE_ADDRESS=skylines.example.com
```

**Requirements:**
- Ports 80 and 443 must be directly accessible from the internet
- DNS must point to your server
- Outbound HTTPS (443/tcp) for ACME challenges

### Custom Certificates

Mount your certificates and modify `docker/Caddyfile.prod`:

```caddy
your-domain.com {
    tls /path/to/cert.pem /path/to/key.pem
    # ... rest of config
}
```

## SMTP Configuration

SkyLines sends emails for password resets and notifications. Configure SMTP
in `.env`:

```ini
SMTP_SERVER=mail.example.com
EMAIL_FROM=SkyLines <no-reply@skylines.example.com>
```

**Important notes:**

- `SMTP_SERVER` connects on **port 25** (plain SMTP, no STARTTLS by default)
- Using `localhost` inside Docker does **not** reach a host MTA — you need
  the host's external IP or a container network alias
- For authenticated SMTP or other ports, modify `config/docker.py`

**Common configurations:**

| Provider | `SMTP_SERVER` value |
|----------|---------------------|
| Host MTA (Postfix, Exim) | Host's external IP or `host.docker.internal` |
| AWS SES | `email-smtp.us-east-1.amazonaws.com` (requires auth) |
| External relay | SMTP server hostname |

## Network and Firewall

### Required Ports

| Port | Protocol | Direction | Purpose |
|------|----------|-----------|---------|
| 80 | TCP | Inbound | HTTP |
| 443 | TCP | Inbound | HTTPS (if using Caddy auto-TLS) |
| 5597 | UDP | Inbound | XCSoar live tracking |
| 25 | TCP | Outbound | SMTP to `SMTP_SERVER` |
| 443 | TCP | Outbound | Let's Encrypt ACME (if using auto-TLS) |

### Docker and Host Firewalls

Docker **bypasses** host firewalls (`ufw`, `firewalld`) for published ports
by default. This is a common security pitfall.

**To restrict access:**

Option 1: Bind to localhost and use an external proxy:

```yaml
# docker-compose.override.yml
services:
  caddy:
    ports:
      - "127.0.0.1:80:80"
```

Option 2: Configure Docker to respect iptables:

```json
// /etc/docker/daemon.json
{
  "iptables": false
}
```

Then manually configure iptables rules.

## Importing Data

SkyLines requires external datasets for full functionality. Data files must
be bind-mounted into containers for import.

### Airports (Welt2000)

Required for takeoff/landing detection and airport display:

```bash
# Download from the welt2000 repository
curl -LO https://github.com/skylines-project/welt2000/raw/master/WELT2000.TXT

# Import
docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/WELT2000.TXT:/data/WELT2000.TXT:ro" \
  api python manage.py import welt2000 --commit /data/WELT2000.TXT
```

### Airspace

Required for airspace warnings and map display. OpenAir files are parsed with
`aerofiles` (no GDAL needed); SUA import is removed and `sua` list lines fail
with a clear error. Unreadable individual airspaces are skipped with a counted
error; a failed country keeps its old rows and is listed in the final error.

```bash
# Option 1: Use the bundled OpenAIP list (all 132 country files, included in the image)
docker compose -f docker-compose.prod.yml run --rm \
  api python manage.py import airspace airspace/airspace_list.txt

# Option 2: Import OpenAir file for a specific country
docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/germany.txt:/data/germany.txt:ro" \
  api python manage.py import airspace --country de --url file:///data/germany.txt --filetype openair
```

The bundled list covers all 132 OpenAIP country files. `gb` replaces the old
`uk` source, and importing `gb` also removes old `uk` rows so Britain is not
drawn twice. Countries that previously kept stale rows from older imports
(for example Croatia, Czechia, Latvia, Lithuania, Namibia and Sweden) are
refreshed like all others.

On a local setup with `docker-compose.yml` and `docker-compose.override.yml`,
import one country directly from OpenAIP. The first run needs the image
built (`docker compose up --build`). With the override, copy the frontend
assets as in [INSTALL.docker.md](../INSTALL.docker.md) or the map page
cannot load.

```bash
docker compose run --rm api python manage.py import airspace --country ch --url https://storage.openaip.net/openaip-system-exports/ch_asp_v2.txt --filetype openair
```

Count the stored rows per class:

```bash
docker compose exec db psql -U postgres -d skylines -c "SELECT airspace_class, COUNT(*) FROM airspace WHERE country_code = 'ch' GROUP BY airspace_class ORDER BY airspace_class;"
```

**Data sources:**
- OpenAIP: <https://www.openaip.net/> (CC BY-NC 4.0, credited on the airspace map layer)

### Elevation Data (SRTM)

Required for terrain display and altitude analysis. See [`srtm/README.md`](../srtm/README.md)
for detailed instructions.

**Quick import for a single region (Alps example):**

```bash
cd srtm
mkdir -p downloads unzipped

# Download tiles covering the Alps
wget -P downloads https://viewfinderpanoramas.org/dem3/L32.zip
wget -P downloads https://viewfinderpanoramas.org/dem3/L33.zip
wget -P downloads https://viewfinderpanoramas.org/dem3/L34.zip

# Extract and import
./extract.sh
docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/unzipped:/data:ro" \
  api sh -c 'raster2pgsql -a -e -s 4326 -t 100x100 /data/*.hgt elevations | psql'
```

**Disk requirements:** ~23 GB in PostgreSQL for the full global dataset.

### Mountain Wave Project

Optional data for wave soaring locations:

```bash
docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/mwp.txt:/data/mwp.txt:ro" \
  api python manage.py import mwp /data/mwp.txt
```

### What Works Without Data

| Data | Missing Impact |
|------|----------------|
| Airports | No takeoff/landing detection, empty airport list |
| Airspace | No airspace overlay on maps |
| Elevation | No terrain display, no ground clearance analysis |
| MWP | No wave markers (cosmetic only) |

Flights can be uploaded and viewed without any imported data.

## Persistent Data

Data is stored in Docker volumes:

| Volume | Contents | Backup Priority |
|--------|----------|-----------------|
| `postgres_data` | PostgreSQL database | **Critical** |
| `files_data` | IGC flight files | **Critical** |
| `redis_data` | Celery broker queue + task results (1-day TTL); may contain PII in task payloads | Low |
| `mapproxy_cache` | Tile cache | Low (regenerated) |
| `caddy_data` | TLS certificates | Recommended |
| `caddy_config` | Caddy config cache | Low |

### Database backup and restore

`python manage.py db backup` runs `pg_dump` (custom format,
`--single-transaction` for a consistent snapshot without locking tables or
downtime) and compresses the dump with zstd. The regenerable `elevations`
table and the transient `tracking_fixes` partitions are excluded. Dumps are
written to `/home/skylines/code/backups` in the container, which is the
`backup_data` volume bind-mounted from `${SKYLINES_BACKUP_DIR:-/srv/skylines/dump}`
on the host:

```bash
# Manual backup -> /srv/skylines/dump/skylines-YYYYMMDD-HHMMSS.dump.zst on the host
docker compose -f docker-compose.prod.yml exec api \
  python manage.py db backup
```

Restore decompresses zstd on the fly and runs `pg_restore` into the database
from `DATABASE_URL` (plain, uncompressed `.dump` files are accepted too).
Stop the `api` and `worker` services first so no writes hit the database
during the restore:

```bash
docker compose -f docker-compose.prod.yml stop api worker

# --clean drops existing objects before recreating them, --if-exists skips
# missing ones; omit both when restoring into an empty database
docker compose -f docker-compose.prod.yml exec api \
  python manage.py db restore /home/skylines/code/backups/skylines-YYYYMMDD-HHMMSS.dump.zst \
    --clean --if-exists

docker compose -f docker-compose.prod.yml start api worker
```

The stack does not delete old dumps. Schedule backups and a 30-day retention
prune with host cron:

```cron
# /etc/cron.d/skylines-backup — nightly backup, prune dumps older than 30 days
0 3 * * * root cd /opt/skylines && docker compose -f docker-compose.prod.yml exec api python manage.py db backup
0 4 * * * root find /srv/skylines/dump -name 'skylines-*.dump.zst' -mtime +30 -delete
```

### File backups (IGC uploads)

The database dump does not include uploaded IGC files. Back up the
`files_data` volume (bind-mounted from `SKYLINES_FILES_DIR`, usually
`/srv/skylines/files`) with your file-level backup tool:

```bash
docker volume inspect skylines_files_data --format '{{ .Mountpoint }}'
# Then backup that directory
```

## Database Migrations

Migrations run automatically on startup via the `migrate` service. For manual
operations:

```bash
# Run migrations
docker compose -f docker-compose.prod.yml run --rm api \
  python manage.py migrate upgrade

# Create fresh database (destructive!)
docker compose -f docker-compose.prod.yml run --rm api \
  python manage.py db create
```

## Managing Services

```bash
# Start all services
docker compose -f docker-compose.prod.yml up -d

# Stop all services
docker compose -f docker-compose.prod.yml down

# Restart a specific service
docker compose -f docker-compose.prod.yml restart api

# View logs
docker compose -f docker-compose.prod.yml logs -f api

# Scale workers (if needed)
docker compose -f docker-compose.prod.yml up -d --scale worker=2

# Update to latest image
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

## Maintenance

### Live Tracking Retention

`tracking_fixes` is time-partitioned (daily partitions). The `tracking-cleanup`
service runs `python manage.py tracking delete-old` hourly out of the box — it
pre-creates the next days of partitions and drops partitions older than the
rolling retention window (`TRACKING_RETENTION_HOURS`, default `48` hours,
effective 48–72h with daily partitions; rolling UTC window, midnight-safe).

No additional setup is required when using Docker Compose; the service starts
automatically with the stack. For non-Compose deployments, schedule the command
via host cron:

```cron
# /etc/cron.d/skylines — hourly partition maintenance (non-Compose only)
0 * * * * /path/to/venv/bin/python /path/to/manage.py tracking delete-old
```

On a non-partitioned database the same command falls back to deleting rows older
than the retention window directly.

## Monitoring

### Health Checks

All services include health checks. View status:

```bash
docker compose -f docker-compose.prod.yml ps
```

Caddy exposes a `/health` endpoint:

```bash
curl http://localhost/health
```

### Logs

```bash
# All services
docker compose -f docker-compose.prod.yml logs -f

# Specific service
docker compose -f docker-compose.prod.yml logs -f api

# With timestamps
docker compose -f docker-compose.prod.yml logs -f -t api
```

### Resource Usage

```bash
docker stats
```

## Troubleshooting

### Services not starting

```bash
# Check service status
docker compose -f docker-compose.prod.yml ps

# Check logs for errors
docker compose -f docker-compose.prod.yml logs api
docker compose -f docker-compose.prod.yml logs db
```

### Database connection issues

```bash
# Verify database is running
docker compose -f docker-compose.prod.yml exec db pg_isready

# Test connection
docker compose -f docker-compose.prod.yml exec api \
  python -c "from skylines.database import db; print(db.engine.execute('SELECT 1').scalar())"
```

### TLS certificate issues

```bash
# Check Caddy logs
docker compose -f docker-compose.prod.yml logs caddy

# Verify certificate
openssl s_client -connect your-domain.com:443 -servername your-domain.com
```

### Live tracking not working

Ensure UDP port 5597 is open:

```bash
# From another machine
nc -u your-server-ip 5597
```

Check firewall rules allow UDP traffic.

### Error diagnosis runbook (502 / 503 / 500 / "Sorry" page)

When a user reports an error page, use this runbook to diagnose the cause.

#### Step 1: Identify the error type

| Symptom | Source | Meaning |
|---|---|---|
| `502 Bad Gateway` | Caddy (reverse proxy) | Caddy cannot reach the `api` container |
| `503 Service Unavailable` | Caddy (reverse proxy) | Caddy health check to `api` failed |
| `500 Internal Server Error` | Flask app | Unhandled exception in Python code |
| `404 Not Found` | Flask app | Route not matched or record not found |
| "Sorry" page (styled) | Ember frontend | Frontend route error (e.g. invalid flight ID) |

#### Step 2: Check Caddy logs (for 502 / 503)

```bash
# Caddy logs are JSON-formatted to stdout
docker compose -f docker-compose.prod.yml logs caddy --since 30m

# Filter for upstream errors
docker compose -f docker-compose.prod.yml logs caddy --since 30m | grep -i "upstream\|dial\|refused\|timeout"
```

**Common causes:**
- `api` container is down or restarting: `docker compose -f docker-compose.prod.yml ps api`
- `api` health check failing: `docker compose -f docker-compose.prod.yml logs api --since 10m`
- Deploy in progress: check `docker compose -f docker-compose.prod.yml ps` for container states

#### Step 3: Check Flask/Gunicorn logs (for 500)

```bash
# Flask app logs (Python tracebacks appear here)
docker compose -f docker-compose.prod.yml logs api --since 30m

# Filter for errors and tracebacks
docker compose -f docker-compose.prod.yml logs api --since 30m | grep -i "error\|traceback\|exception"

# Follow logs in real time while reproducing the error
docker compose -f docker-compose.prod.yml logs -f api
```

**What to look for:**
- Python tracebacks with file paths and line numbers
- `current_app.logger.exception()` output (e.g. from `analyse_flight()`)
- Database connection errors (`SQLAlchemyError`, `psycopg2` errors)
- Redis connection errors (`Cannot connect to Redis server`)

#### Step 4: Check worker logs (for analysis/upload failures)

Flight analysis runs in Celery workers. If uploads or analysis fail:

```bash
docker compose -f docker-compose.prod.yml logs worker --since 30m
```

#### Step 5: Check database logs (for data-related errors)

```bash
docker compose -f docker-compose.prod.yml logs db --since 30m | grep -i "error\|fatal\|panic"
```

#### Step 6: Reproduce and correlate

```bash
# Follow all logs while reproducing the user's action
docker compose -f docker-compose.prod.yml logs -f -t

# Or follow just the API with timestamps
docker compose -f docker-compose.prod.yml logs -f -t api
```

Match the timestamp of the user's report with log entries. The `-t` flag adds
timestamps to each log line for correlation.

#### Quick reference: all logs at once

```bash
# Last 100 lines from all services
docker compose -f docker-compose.prod.yml logs --tail=100

# Everything since a specific time
docker compose -f docker-compose.prod.yml logs --since 2026-01-15T10:00:00

# Export logs to a file for offline analysis
docker compose -f docker-compose.prod.yml logs --since 1h > /tmp/skylines-logs.txt
```

## Upgrading

### Airspace imports after the Python 3.12 cutover (v0.4.0)

The Python 3.12 image does not provide the removed GDAL OpenAir/SUA drivers.
OpenAir files are now parsed with `aerofiles`, so no GDAL is needed; SUA
import is removed. The importer parses before deleting existing rows, so a
failed country keeps its old airspaces and is listed in the final error.
The bundled `airspace/airspace_list.txt` points at OpenAIP's files; do not
treat a failed refresh as a successful update.

### Celery 3 to Celery 5 cutover (v0.4.0)

Celery 3 queues tasks as pickle, while Celery 5 accepts JSON only by default.
Do not run the deploy script or a manual `up -d` while old jobs may remain.
Celery 5 may log part of a rejected pickle's contents, including a pilot's
WeGlide user ID and birthday. Keep rejected-task logs out of tickets and chat.

1. Stop the API and pause any manual commands that enqueue tasks. Keep the old
   worker running so it can finish the queue:

   ```bash
   cd /opt/skylines
   docker compose -f docker-compose.prod.yml stop api
   ```

2. Repeat these checks until **all three counts are zero**:

   ```bash
   docker compose -f docker-compose.prod.yml exec -T redis redis-cli LLEN celery
   docker compose -f docker-compose.prod.yml exec -T redis redis-cli HLEN unacked
   docker compose -f docker-compose.prod.yml exec -T redis redis-cli ZCARD unacked_index
   ```

   `LLEN` covers queued jobs; `HLEN` and `ZCARD` cover deliveries still being
   processed. If any count is non-zero, keep waiting with the old worker
   running. Draining before worker replacement is still required to avoid
   **duplicate** execution — with Redis AOF persistence, queued jobs survive
   restarts and may be redelivered after `visibility_timeout` (default 3600s).
   Do not delete Redis keys — the queue now persists in the `redis_data` volume.

3. Once all counts are zero, stop the old worker and deploy the new digest:

   ```bash
   docker compose -f docker-compose.prod.yml stop worker
   ./scripts/deploy.sh sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
   ```

4. Confirm that the new worker answers through the configured Redis broker,
   not Celery's default AMQP broker:

   ```bash
   docker compose -f docker-compose.prod.yml exec -T worker python - <<'PY'
   from skylines import create_celery_app
   create_celery_app()
   from skylines.worker.celery import celery
   assert celery.control.inspect().ping(), "No Celery worker responded"
   print("Celery worker OK:", celery.conf.broker_url)
   PY
   ```

### Using the deploy script (recommended)

The `scripts/deploy.sh` script handles digest-pinned deployments with validation
and health checks:

```bash
# Deploy a specific image by digest
./scripts/deploy.sh sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef

# Dry-run mode (validate without deploying)
DRY_RUN=1 ./scripts/deploy.sh sha256:...

# Custom installation path
SKYLINES_DIR=/srv/skylines ./scripts/deploy.sh sha256:...
```

The script:
- Validates digest format (rejects moving tags like `:latest`)
- Pulls and verifies the image
- Persists `SKYLINES_IMAGE` to `.env` atomically (safe for later manual restarts)
- Validates compose configuration
- Rolls out app services with health checks (exits non-zero if API fails to become healthy), then restarts Caddy. Changes to `db` or `redis` configuration are not rolled out by the script and need a planned restart in a maintenance window.
- Prints rollback command with the previous digest

`COMPOSE_FILE` defaults to `docker-compose.prod.yml` only when unset in both the
environment and `.env`. If your `.env` sets `COMPOSE_FILE` (e.g., for staging
overrides), the script respects it.

Find digests in GitHub Actions job summaries or the [GHCR package page](https://github.com/skylines-project/skylines/pkgs/container/skylines).

### Configuration file sync

The deploy script only updates the Docker image digest in `.env`. It does **not**
sync `docker-compose.prod.yml` or `docker/Caddyfile.prod` from the repository.
When PRs change these files, sync them manually:

```bash
# From your local repo checkout:
scp docker-compose.prod.yml root@<prod-host>:/opt/skylines/
scp docker/Caddyfile.prod root@<prod-host>:/opt/skylines/docker/

# On the prod host, validate and reload:
cd /opt/skylines
docker compose -f docker-compose.prod.yml config --quiet  # validate compose
docker exec skylines-caddy-1 caddy reload --config /etc/caddy/Caddyfile
```

Changes to `db` or `redis` service definitions (image, command, volumes) require
a container recreate, not just a reload:

```bash
docker compose -f docker-compose.prod.yml up -d --force-recreate <service>
```

### Manual upgrade

For manual deployments without the script:

```bash
# Update SKYLINES_IMAGE in .env to new digest
# Then:
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

### Building locally

```bash
git pull
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
```

### Database migrations

Migrations run automatically. For major upgrades, backup first:

```bash
# Backup
docker compose -f docker-compose.prod.yml exec db \
  pg_dump -U skylines skylines > backup-pre-upgrade.sql

# Upgrade
docker compose -f docker-compose.prod.yml down
git pull
docker compose -f docker-compose.prod.yml up -d

# Verify
docker compose -f docker-compose.prod.yml logs migrate
```

### Upgrading to decoupled MapProxy/MapServer (v0.3.0+)

Starting with v0.3.0, MapProxy and MapServer run in dedicated containers instead
of the main application image. Existing deployments need to:

1. **Add `MAPSERVER_PGPASSWORD` to `.env`** — Generate a strong password:

   ```bash
   echo "MAPSERVER_PGPASSWORD=$(openssl rand -hex 16)" >> .env
   ```

2. **Restart the stack** — The `migrate` service automatically runs
   `manage.py db grant_mapserver` to create the read-only `mapserver` database
   role, apply the necessary grants, and revoke `CREATE` on schema `public`
   from `PUBLIC` (so non-owner roles cannot create objects there).

The new containers (`mapserver` and `mapproxy`) start automatically and connect
to the existing database using the new read-only role.

## Security Considerations

1. **Never commit `.env`** — It contains secrets
2. **Use strong passwords** — Generate with `openssl rand -hex 32`
3. **Keep Docker updated** — Regularly update Docker and base images
4. **Limit network access** — Only expose required ports
5. **Enable firewall** — Use ufw or iptables to restrict access
6. **Regular backups** — Automate PostgreSQL and file backups
7. **Monitor logs** — Watch for suspicious activity

## Related Documentation

- [INSTALL.docker.md](../INSTALL.docker.md) — Development setup with Docker
- [srtm/README.md](../srtm/README.md) — Elevation data import
- [Issue #2608](https://github.com/skylines-project/skylines/issues/2608) — Database seed data
- [Issue #2615](https://github.com/skylines-project/skylines/issues/2615) — Tracking data cleanup
- [Issue #2622](https://github.com/skylines-project/skylines/issues/2622) — Reference data sources

## Development vs Production

| Aspect | Development | Production |
|--------|-------------|------------|
| Compose file | `docker-compose.yml` | `docker-compose.prod.yml` |
| Caddyfile | `docker/Caddyfile` | `docker/Caddyfile.prod` |
| TLS | Disabled | External proxy or Caddy auto-TLS |
| Debug mode | Enabled | Disabled |
| Credentials | Hardcoded | Environment variables |
| Restart policy | `on-failure` | `unless-stopped` |
| Volumes | Source mounts | Named volumes only |
| Container user | root | 10001:10001 |
| Filesystem | Read-write | Read-only |
