# =============================================================================
# Stage 1: Build the Ember.js frontend
# =============================================================================
FROM node:20-bookworm AS frontend

RUN npm install -g bower

WORKDIR /build

# Install JS dependencies first (cached layer)
COPY ember/package.json ember/yarn.lock ember/bower.json /build/ember/
COPY ember/scripts/ /build/ember/scripts/
RUN cd /build/ember && yarn install --frozen-lockfile --non-interactive
RUN cd /build/ember && bower install --allow-root

# Copy the full ember source and build
COPY ember/ /build/ember/

# git-repo-info needs a git repo to read the SHA; create a stub so it
# doesn't return null (which crashes ember-cli with "slice of null").
RUN cd /build/ember && \
    git init && \
    git config user.email "build@docker" && \
    git config user.name "docker" && \
    git add -A && \
    git commit -m "docker build"

# .ember-cli sets outputPath to ../skylines/frontend/static
RUN mkdir -p /build/skylines/frontend
RUN cd /build/ember && yarn build --environment=production


# =============================================================================
# XCSoar Python module builder
# =============================================================================
FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS xcsoar-builder

ARG XCSOAR_COMMIT=3f1a96c3a1e7395fc040cb2b4ebef58b0a66b7ff

ENV DEBIAN_FRONTEND=noninteractive

# Build dependencies: XCSoar's makefile checks for these libs at startup
# even though the python module only links libfmt at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
    make g++ binutils binutils-gold pkg-config quilt ca-certificates git bzip2 \
    zlib1g-dev libfmt-dev libsqlite3-dev \
    libcurl4-openssl-dev libsodium-dev libc-ares-dev libdbus-1-dev \
    libasound2-dev libfreetype-dev libjpeg-dev libtiff-dev liblua5.4-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Clone XCSoar at pinned commit
# shortcut: XCSoar #3697 (6b518031) drops tp3; remove when the pin contains the fix
RUN git init xcsoar && cd xcsoar && \
    git fetch --depth=1 https://github.com/XCSoar/XCSoar.git ${XCSOAR_COMMIT} && \
    git checkout FETCH_HEAD && \
    sed -i \
        -e 's/FindRange({triangle.tp1, triangle.tp2})/FindRange({triangle.tp1, triangle.tp3})/' \
        src/Engine/Contest/Solvers/TriangleContest.cpp && \
    grep -qF 'FindRange({triangle.tp1, triangle.tp3})' \
        src/Engine/Contest/Solvers/TriangleContest.cpp

WORKDIR /build/xcsoar
RUN make DEBUG=n python -j$(nproc)

RUN strip output/UNIX_PYTHON/opt/bin/xcsoar.so -o /build/xcsoar.so && \
    python3 -c "import sys; sys.path.insert(0, '/build'); import xcsoar; print('xcsoar module OK')"

FROM scratch AS xcsoar-output
COPY --from=xcsoar-builder /build/xcsoar.so /xcsoar.so


# =============================================================================
# Locked Python dependencies - default packages for runtime, dev for tests
# =============================================================================
FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS python-builder

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIPENV_VENV_IN_PROJECT=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libgeos-dev \
    libproj-dev \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Keep Pipenv out of /usr/local so it is not copied into the runtime image.
RUN python -m pip install --user pipenv==2026.20.3

WORKDIR /build
COPY Pipfile Pipfile.lock /build/
RUN /root/.local/bin/pipenv verify && \
    /root/.local/bin/pipenv requirements --hash > /tmp/requirements.txt && \
    PYTHONNOUSERSITE=1 python -m pip install --require-hashes --no-deps \
        --no-binary=alembic,mako -r /tmp/requirements.txt

FROM python-builder AS python-test-builder
RUN /root/.local/bin/pipenv requirements --dev-only --hash \
        > /tmp/requirements-dev.txt && \
    PYTHONNOUSERSITE=1 python -m pip install --require-hashes --no-deps \
        --no-binary=alembic,mako -r /tmp/requirements-dev.txt


# =============================================================================
# XCSoar wrapper tests with the locked runtime dependencies
# =============================================================================
FROM python-test-builder AS xcsoar-test

RUN apt-get update && apt-get install -y --no-install-recommends \
    libfmt10 libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=xcsoar-builder /build/xcsoar.so /usr/local/lib/python3.12/site-packages/

WORKDIR /skylines
COPY --from=xcsoar-builder /build/xcsoar/python/test/test_xcsoar.py upstream_test/
COPY config/ config/
COPY skylines/ skylines/
COPY tests/__init__.py tests/
COPY tests/data/ tests/data/
COPY tests/lib/xcsoar/ tests/lib/xcsoar/

RUN python upstream_test/test_xcsoar.py tests/data/2018-04-14-fla-6ng-01.igc \
        > /tmp/upstream.log 2>&1 || (cat /tmp/upstream.log; exit 1) && \
    echo "Upstream test_xcsoar.py: OK"

RUN python -m pytest -v --noconftest --disable-warnings -p no:cacheprovider \
    tests/lib/xcsoar


# =============================================================================
# Runtime image - only runtime dependencies, no compilers
# =============================================================================
FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS backend-base

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libfmt10 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=python-builder /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY --from=python-builder /usr/local/bin/gunicorn /usr/local/bin/gunicorn
COPY --from=python-builder /usr/local/bin/celery /usr/local/bin/celery
COPY --from=xcsoar-builder /build/xcsoar.so /usr/local/lib/python3.12/site-packages/xcsoar.so

WORKDIR /home/skylines/code

# Copy application code
COPY skylines/ /home/skylines/code/skylines/
COPY config/ /home/skylines/code/config/
COPY migrations/ /home/skylines/code/migrations/
COPY backend/ /home/skylines/code/backend/
COPY airspace/ /home/skylines/code/airspace/
COPY manage.py wsgi_skylines.py /home/skylines/code/
COPY pytest.ini AUTHORS.md LICENSE CHANGELOG.md /home/skylines/code/

# Copy built frontend assets from Stage 1
COPY --from=frontend /build/skylines/frontend/static/ /home/skylines/code/skylines/frontend/static/

# Create directories for runtime data
RUN mkdir -p /home/skylines/code/htdocs/files \
             /home/skylines/code/htdocs/srtm

# Provide version + commit SHA at build time for /api/version endpoint
ARG SKYLINES_VERSION=""
ARG GIT_SHA=""
ENV SKYLINES_VERSION=${SKYLINES_VERSION}
ENV SKYLINES_GIT_SHA=${GIT_SHA}

# Create non-root user (UID/GID 10001 to avoid collision with host users)
RUN groupadd -g 10001 skylines && \
    useradd -u 10001 -g 10001 -s /bin/false skylines

# Writable runtime directories owned by skylines user
RUN chown 10001:10001 /home/skylines/code/htdocs/files \
                      /home/skylines/code/htdocs/srtm

EXPOSE 5000

ENV SKYLINES_CONFIG=/home/skylines/code/config/docker.py

USER 10001:10001

CMD ["gunicorn", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "4", \
     "--timeout", "120", \
     "wsgi_skylines:application"]


# =============================================================================
# Test image - runtime plus locked development dependencies
# =============================================================================
FROM backend-base AS backend-test

USER root
COPY --from=python-test-builder /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY --from=python-test-builder /usr/local/bin/flake8 /usr/local/bin/flake8
COPY tests/ /home/skylines/code/tests/
COPY .github/scripts/check_known_failures.py /home/skylines/code/.github/scripts/check_known_failures.py
COPY setup.cfg /home/skylines/code/setup.cfg
COPY ember/package.json /home/skylines/code/ember/package.json
COPY mapserver/ /home/skylines/code/mapserver/
RUN chown -R 10001:10001 /home/skylines/code
USER 10001:10001

# Keep the default build target identical to the production runtime.
FROM backend-base AS backend
