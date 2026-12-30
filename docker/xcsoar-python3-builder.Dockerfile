# =============================================================================
# XCSoar Python 3 Module Builder
# =============================================================================
# Standalone recipe for building the upstream XCSoar Python extension (xcsoar.so).
# Part of #2712; intended for #2715 to integrate into the main Dockerfile.
#
# Usage:
#   docker build -f docker/xcsoar-python3-builder.Dockerfile --target test .
#   docker build -f docker/xcsoar-python3-builder.Dockerfile --target output -o out .
# =============================================================================

FROM python:3.12-slim-trixie AS builder

# XCSoar commit with Python 3 port (Dec 2026)
ARG XCSOAR_COMMIT=3f1a96c3a1e7395fc040cb2b4ebef58b0a66b7ff

ENV DEBIAN_FRONTEND=noninteractive

# Build dependencies: XCSoar's makefile checks for these libs at startup
# even though the python module only links libfmt at runtime.
# python3-dev not needed: the official image ships headers in /usr/local/include.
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

# Build optimized Python module
WORKDIR /build/xcsoar
RUN make DEBUG=n python -j$(nproc)

# Strip and copy to known location (~1MB stripped vs ~34MB unstripped)
RUN strip output/UNIX_PYTHON/opt/bin/xcsoar.so -o /build/xcsoar.so && \
    python3 -c "import sys; sys.path.insert(0, '/build'); import xcsoar; print('xcsoar module OK')"

# =============================================================================
# Output stage - extract just the .so file
# =============================================================================
FROM scratch AS output
COPY --from=builder /build/xcsoar.so /xcsoar.so

# =============================================================================
# Test stage - verify API compatibility with SkyLines call sites
# =============================================================================
FROM python:3.12-slim-trixie AS test

# Runtime dependency: only libfmt (ldd shows only libfmt + libc/libm/libstdc++)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libfmt10 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/xcsoar.so /usr/local/lib/python3.12/site-packages/

# shortcut: test-only versions until #2714 provides a Python 3 Pipfile
RUN pip install --no-cache-dir \
    flask==2.2.5 werkzeug==2.2.3 flask-sqlalchemy==2.5.1 sqlalchemy==1.4.54 \
    geoalchemy2==0.13.3 shapely==2.0.7 pytz==2024.2 pytest==8.3.5 mock==4.0.3 \
    redis==8.2.1 kombu==5.7.0

WORKDIR /skylines
COPY --from=builder /build/xcsoar/python/test/test_xcsoar.py upstream_test/
COPY config/ config/
COPY skylines/ skylines/
COPY tests/__init__.py tests/
COPY tests/data/ tests/data/
COPY tests/lib/xcsoar/ tests/lib/xcsoar/

# Upstream's smoke script needs a flight with a detected release.
RUN python3 upstream_test/test_xcsoar.py tests/data/2018-04-14-fla-6ng-01.igc \
        > /tmp/upstream.log 2>&1 || (cat /tmp/upstream.log; exit 1) && \
    echo "Upstream test_xcsoar.py: OK"

# Skip tests/conftest.py, which only adds fixtures these tests do not use.
RUN python3 -m pytest -v --noconftest --disable-warnings -p no:cacheprovider \
    tests/lib/xcsoar
