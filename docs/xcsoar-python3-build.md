# XCSoar Python 3 Module Build

Standalone recipe for the upstream XCSoar Python extension. Part of #2712;
intended for #2715 to integrate into the main Dockerfile.

## Pinned Commit

```
Repository: https://github.com/XCSoar/XCSoar
Commit:     3f1a96c3a1e7395fc040cb2b4ebef58b0a66b7ff
```

## Build

```bash
docker build -f docker/xcsoar-python3-builder.Dockerfile --target test .
```

Build deps: `g++ binutils-gold pkg-config bzip2 quilt zlib1g-dev libfmt-dev
libsqlite3-dev libcurl4-openssl-dev libsodium-dev libc-ares-dev libdbus-1-dev
libasound2-dev libfreetype-dev libjpeg-dev libtiff-dev liblua5.4-dev`

Runtime dep (trixie): `libfmt10`

Output: `output/UNIX_PYTHON/opt/bin/xcsoar.so` (~1MB stripped)

## #2638 Guard

Measured on commit 3f1a96c: `reduce()` on a 0-fix Flight aborts with SIGABRT,
while 1-fix and 2-fix work. The existing `len(fixes) >= 2` guards stay.

## Call Sites

| File | API |
|------|-----|
| `lib/xcsoar_/flightpath.py` | `Flight()`, `setQNH()`, `path()`, `reduce()` |
| `lib/xcsoar_/analysis.py` | `Flight()`, `times()`, `analyse()` |
| `api/views/flights.py` | `Flight()`, `reduce()`, `encode()` |
| `api/views/tracking.py` | `Flight()`, `reduce()`, `encode()` |
| `api/views/upload.py` | `xcsoar.encode()` |
| `model/airspace.py` | `Airspaces()`, `addPolygon()`, `optimise()`, `findIntrusions()` |
