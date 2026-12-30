# Docker

[Docker](http://www.docker.com/) can be used to set up a development environment
for *SkyLines*, even if you're not running Linux as your operating system.

The environment configuration is described in the
[docker-compose.yml](docker-compose.yml) file.

The same setup is also used on GitHub to run the tests.

## Quick start (recommended)

The simplest way to run SkyLines is with the multi-stage Dockerfile, which
builds the Ember frontend inside the image — no host Node/yarn required:

```bash
docker compose -f docker-compose.yml up --build
```

This runs only `docker-compose.yml` (ignoring the dev override file) so the
baked frontend assets from the Dockerfile's Ember build stage are used.

Open <http://localhost/> to see the app.

## Development with docker-compose.override.yml

The repo includes a `docker-compose.override.yml` that exposes debug ports
and bind-mounts source directories for live backend reloading. Docker Compose
automatically merges it when you run:

```bash
docker compose up --build
```

**Important caveat:** the override bind-mounts `./skylines` over the image's
`/home/skylines/code/skylines` directory. This hides the baked frontend assets
at `skylines/frontend/static/` (including `index.html`), so the app will return
HTTP 500 if that directory doesn't exist on the host.

### Option A — Copy frontend assets from a one-off build (no host yarn)

Build a temporary frontend image and copy the assets out:

```bash
docker build --target frontend -t skylines-frontend .
docker run --rm skylines-frontend tar -C /build -cf - skylines/frontend/static | tar -xf -
```

Now `./skylines/frontend/static/` exists on the host and the bind-mount works.
Re-run these commands whenever you update `ember/` and need a fresh frontend.

### Option B — Build on the host (if you have Node/yarn)

If you already have Node 20+ and yarn installed:

```bash
cd ember
yarn install --frozen-lockfile
yarn build          # outputs to ../skylines/frontend/static/
cd ..
docker compose up --build
```

### Option C — Skip the override entirely

If you only need to run the app (not edit backend code with live reload):

```bash
docker compose -f docker-compose.yml up --build
```

## Importing airports and airspaces

GIS tables (airports, airspaces, mountain wave project) start empty. For a
useful local map and airport search, import at least the Welt2000 airport
database:

```bash
curl -LO https://github.com/skylines-project/welt2000/raw/master/WELT2000.TXT
docker compose run --rm \
  -v "$PWD/WELT2000.TXT:/data/WELT2000.TXT:ro" \
  api python manage.py import welt2000 --commit /data/WELT2000.TXT
```

Airspaces (used by MapServer / MapProxy) can be imported similarly. On
Python 3.12, these legacy OpenAir/SUA commands raise `ImportError` until
[#2802](https://github.com/skylines-project/skylines/issues/2802) is implemented;
see [the deployment limitation](docs/DEPLOY.docker.md#legacy-airspace-imports-after-the-python-312-cutover-v040).

```bash
docker compose run --rm api python manage.py import airspace \
  airspace/airspace_list.txt airspace/airspace_blacklist.txt
```

Production deployment steps, including fuller GIS import examples, are in
[docs/DEPLOY.docker.md](docs/DEPLOY.docker.md).

## Running tests

Build the test image once, then launch the testsuite:

```bash
SKYLINES_BUILD_TARGET=backend-test docker compose build api
SKYLINES_BUILD_TARGET=backend-test \
  docker compose run --rm --entrypoint sh api \
  -c 'unset SKYLINES_CONFIG; exec python -m pytest -vv'
```

Unsetting `SKYLINES_CONFIG` lets `config/testing.py` inherit `DEBUG=True` from
the default config instead of the production Docker config.

You can restrict the unit tests to run by passing a file or a folder:

```bash
SKYLINES_BUILD_TARGET=backend-test \
  docker compose run --rm --entrypoint sh api \
  -c 'unset SKYLINES_CONFIG; exec python -m pytest -vv tests/api/views/clubs/'
```

See the [pytest documentation](https://docs.pytest.org/en/stable/contents.html)
for more details.
