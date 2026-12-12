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
# Stage 2: Python builder - compiles native extensions
# =============================================================================
FROM debian:buster-slim AS python-builder

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1

# Buster is archived; point apt to archive.debian.org
RUN echo "deb http://archive.debian.org/debian buster main" > /etc/apt/sources.list && \
    echo "deb http://archive.debian.org/debian-security buster/updates main" >> /etc/apt/sources.list

# Build-time dependencies: compilers, dev headers, pip tooling
RUN apt-get update && apt-get install -y --no-install-recommends \
    python2.7 \
    python-pip \
    python-setuptools \
    python-wheel \
    python-dev \
    build-essential \
    libpq-dev \
    libgeos-dev \
    libproj-dev \
    libffi-dev \
    libssl-dev \
    libboost-python-dev \
    zlib1g-dev \
    cmake \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install pipenv into ~/.local so it stays out of /usr/local (not shipped)
RUN pip install --user pipenv==2020.11.15

WORKDIR /build

# Install Python dependencies from lockfile into /usr/local
COPY Pipfile Pipfile.lock /build/
RUN /root/.local/bin/pipenv lock -r > /tmp/requirements.txt 2>/dev/null && \
    grep -v xcsoar /tmp/requirements.txt > /tmp/requirements-core.txt && \
    pip install -r /tmp/requirements-core.txt && \
    pip install xcsoar==0.7.0


# =============================================================================
# Stage 3: Runtime image - only runtime dependencies, no compilers
# =============================================================================
FROM debian:buster-slim AS backend

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1

# Buster is archived; point apt to archive.debian.org
RUN echo "deb http://archive.debian.org/debian buster main" > /etc/apt/sources.list && \
    echo "deb http://archive.debian.org/debian-security buster/updates main" >> /etc/apt/sources.list

# Runtime dependencies only: interpreter, shared libraries, mapserver, curl
RUN apt-get update && apt-get install -y --no-install-recommends \
    python2.7 \
    libpython2.7 \
    libpq5 \
    libgeos-c1v5 \
    libproj13 \
    libffi6 \
    libssl1.1 \
    libboost-python1.67.0 \
    zlib1g \
    cgi-mapserver \
    fonts-dejavu-core \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder stage
COPY --from=python-builder /usr/local/lib/python2.7/dist-packages/ /usr/local/lib/python2.7/dist-packages/
COPY --from=python-builder /usr/local/bin/gunicorn /usr/local/bin/gunicorn
COPY --from=python-builder /usr/local/bin/celery /usr/local/bin/celery

WORKDIR /home/skylines/code

# Copy application code
COPY skylines/ /home/skylines/code/skylines/
COPY config/ /home/skylines/code/config/
COPY migrations/ /home/skylines/code/migrations/
COPY backend/ /home/skylines/code/backend/
COPY mapproxy/ /home/skylines/code/mapproxy/
COPY mapserver/ /home/skylines/code/mapserver/
COPY manage.py wsgi_skylines.py wsgi_mapproxy.py /home/skylines/code/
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
                      /home/skylines/code/htdocs/srtm && \
    mkdir -p /home/skylines/code/mapproxy/cache_data && \
    chown 10001:10001 /home/skylines/code/mapproxy/cache_data

EXPOSE 5000

ENV SKYLINES_CONFIG=/home/skylines/code/config/docker.py

USER 10001:10001

CMD ["gunicorn", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "4", \
     "--timeout", "120", \
     "wsgi_skylines:application"]
