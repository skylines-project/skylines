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
RUN git init xcsoar && cd xcsoar && \
    git fetch --depth=1 https://github.com/XCSoar/XCSoar.git ${XCSOAR_COMMIT} && \
    git checkout FETCH_HEAD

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

# API compatibility tests for SkyLines call sites:
# - Flight: setQNH, path, reduce, times, analyse
# - Airspaces: addPolygon, optimise, findIntrusions
# - encode (signed, double)
# - #2638: 0-fix reduce() crashes (SIGABRT), 1-fix and 2-fix work
RUN python3 << 'EOF'
import xcsoar
from datetime import datetime, timedelta
import subprocess
import sys

print('=== SkyLines API Compatibility Tests ===')

# Fix tuple format matching skylines/lib/xcsoar_/flightpath.py FlightPathFix:
# (datetime, seconds_of_day, location, gps_alt, pressure_alt, enl, track, groundspeed, tas, ias, siu, elevation)
base_time = datetime(2026, 12, 28, 10, 0, 0)
fixes = [
    (base_time, 36000, {'latitude': 50.0, 'longitude': 8.0}, 500, 500, None, 90, 50, None, None, 8, 400),
    (base_time + timedelta(seconds=60), 36060, {'latitude': 50.01, 'longitude': 8.01}, 550, 550, None, 95, 55, None, None, 8, 410),
    (base_time + timedelta(seconds=120), 36120, {'latitude': 50.02, 'longitude': 8.02}, 600, 600, None, 100, 60, None, None, 8, 420),
]

# Flight API (flightpath.py, analysis.py, api/views/flights.py, tracking.py)
flight = xcsoar.Flight(fixes)
flight.setQNH(1013.25)
assert len(flight.path()) == 3, 'path() failed'
flight.reduce(threshold=0, max_points=100)
assert isinstance(flight.times(), list), 'times() failed'
analysis = flight.analyse(
    base_time - timedelta(seconds=300), base_time,
    base_time + timedelta(seconds=120), base_time + timedelta(seconds=420),
    full=512, triangle=1024, sprint=64, max_iterations=100000, max_tree_size=1000000)
assert isinstance(analysis, dict), 'analyse() failed'
print('Flight API: OK')

# encode (api/views/flights.py, tracking.py, upload.py)
assert xcsoar.encode([1, 2, 3], method='signed') == 'AAA', 'encode signed failed'
xcsoar.encode([50.0, 50.01], floor=1e5, method='double')
print('encode: OK')

# Airspaces API (model/airspace.py)
airspaces = xcsoar.Airspaces()
airspaces.addPolygon(
    [{'latitude': 50.0, 'longitude': 8.0}, {'latitude': 50.1, 'longitude': 8.0},
     {'latitude': 50.1, 'longitude': 8.1}, {'latitude': 50.0, 'longitude': 8.1},
     {'latitude': 50.0, 'longitude': 8.0}],
    '123', 'D', 0, 'AGL', 5000, 'MSL')
airspaces.optimise()
assert isinstance(airspaces.findIntrusions(flight), dict), 'findIntrusions failed'
print('Airspaces API: OK')

# #2638: reduce() edge cases
xcsoar.Flight(fixes[:2]).reduce(threshold=0, max_points=100)  # 2-fix OK
xcsoar.Flight(fixes[:1]).reduce(threshold=0, max_points=100)  # 1-fix OK
print('reduce 2-fix, 1-fix: OK')

# 0-fix reduce() aborts - run in subprocess to verify without crashing test
result = subprocess.run([sys.executable, '-c',
    'import xcsoar; xcsoar.Flight([]).reduce(threshold=0, max_points=100)'],
    capture_output=True, timeout=10)
assert result.returncode == -6, f'0-fix reduce expected SIGABRT (-6), got {result.returncode}'
print('reduce 0-fix: SIGABRT (existing len(fixes) >= 2 guards stay)')

print('All tests passed')
EOF
