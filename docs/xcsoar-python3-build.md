# XCSoar Python 3 Module Build

The upstream XCSoar Python extension is built in the main `Dockerfile`.
Part of #2712 and integrated with the Python 3.12 runtime in #2715.

## Pinned Commit

```
Repository: https://github.com/XCSoar/XCSoar
Commit:     3f1a96c3a1e7395fc040cb2b4ebef58b0a66b7ff
```

This was the newest commit touching `python/` or `build/python.mk` when
checked on 2026-12-29. The latest release (`v7.47.1`) does not include the
December 2026 Python 3 fixes.

## Build

```bash
docker build --target xcsoar-test -t skylines:xcsoar-test .
docker build --target xcsoar-output -o /tmp/xcsoar-out .
docker build --target backend -t skylines:py312 .
```

Build deps: `g++ binutils-gold pkg-config bzip2 quilt zlib1g-dev libfmt-dev
libsqlite3-dev libcurl4-openssl-dev libsodium-dev libc-ares-dev libdbus-1-dev
libasound2-dev libfreetype-dev libjpeg-dev libtiff-dev liblua5.4-dev`

Runtime dep (trixie): `libfmt10`

Output: `output/UNIX_PYTHON/opt/bin/xcsoar.so` (~1MB stripped)

## Tests

The `xcsoar-test` stage runs two suites on Python 3.12 with the default and
development packages exported from `Pipfile.lock`:

- `tests/lib/xcsoar/` (25 tests) runs the unmodified wrapper and models,
  without a database. Before the runtime switch, the same tests ran against
  `xcsoar==0.7.0` on Python 2.7. `real_flight_test.py` analyses the recorded
  flights `tests/data/simple.igc`, `tests/data/2018-04-14-fla-6ng-01.igc`, and
  `792xaaa1.igc` extracted from `tests/data/igcs.zip`, and repeats the
  `xcsoar` calls made by the API views and `model/airspace.py`. The other tests
  also use `empty.igc` and `single_fix.igc`.
- Upstream's `python/test/test_xcsoar.py` runs on
  `2018-04-14-fla-6ng-01.igc`, because it needs a flight with a release.

The `backend-test` target adds the locked development dependencies and the
full API suite. It needs PostGIS and Redis. CI runs the entire suite once and
writes JUnit XML. `.github/scripts/check_known_failures.py` allows only the
nine listed tests in `tests/commands/import_/test_airspace.py`, and only when
their failure is exactly `ModuleNotFoundError: No module named 'osgeo'`; any
other failure, error, or inconsistent pytest result fails the required
`Backend` job. The test container unsets `SKYLINES_CONFIG` so the testing
config inherits `DEBUG=True` from `config/default.py`.

## Differences from xcsoar 0.7.0

The upstream module rejects floats wherever it expects integers
(`PyLong_AsLong`), while Python 2 truncated them. Passing a float to
`Flight()` or to `encode(method="signed")` raises `SystemError`. These
call sites now cast with `int()` so behaviour matches Python 2 truncation:

- `skylines/lib/xcsoar_/flightpath.py`: `get_elevation()` stores elevations
  as ints before they reach `Flight()` in `analysis.py` and
  `model/airspace.py`.
- `skylines/api/views/upload.py`: the altitudes passed to `encode()`
  (rounded by `pressure_alt_to_qnh_alt()`, not truncated).
- `skylines/api/views/flights.py`: the elevations passed to `encode()`.
- `skylines/api/views/tracking.py`: `groundspeed` and `tas` of each fix.

`Flight()` and `encode()` also take and return `str` only, never `bytes`.

## Triangle Solver Correction

Upstream commit `6b518031` changed the closing-pair lookup from turnpoints
`tp1..tp3` to `tp1..tp2`. On the pinned commit this can put the finish before
the third turnpoint: `simple.igc` produced a 132 s trace instead of 142 s, and
`792xaaa1.igc` produced 4395 m instead of 3685 m. The builder changes the
second lookup bound back to `triangle.tp3` until the pinned XCSoar commit
contains the fix for [upstream #3697](https://github.com/XCSoar/XCSoar/issues/3697).
Updating the pin to a fixed commit and removing this workaround must be reviewed
together.

With that one-line correction, the encoded OLC classic and triangle API traces
match `xcsoar 0.7.0` exactly on `simple.igc`, `2018-04-14-fla-6ng-01.igc`, and
`792xaaa1.igc` from `tests/data/igcs.zip`. The short-flight and `792xaaa1.igc`
tests assert the corrected distances, durations, and chronological triangle
trace times; both fail without the correction.

## Remaining Differences from xcsoar 0.7.0

Analysis periods, reduced locations, and barogram times matched on those three
fixtures. Some other results differ:

- `simple.igc`: no DMSt result because of the official 50-point minimum.
- `Flight.encode()["altitude"]` differs by 1 m at a few points because the old
  fixed-point and new double QNH conversions cross integer boundaries
  differently. On `simple.igc`, only one of 38 altitudes changes (206 m to
  205 m); the Python 3 expectation in `tests/api/views/flights/read_test.py`
  records that measured value.

## #2638 Guard

Upstream has not fixed this. `DouglasPeuckerMod::Classify()` still writes to
`fixes[start]` when the range is empty, and `DouglasPeuckerMod.cpp` was last
changed in 2023.

Measured on commit 3f1a96c: `reduce()` on a 0-fix Flight, or on a time range
after the last fix, hits a `std::vector` bounds assertion and aborts with
SIGABRT. 1-fix and 2-fix work. The existing `len(fixes) >= 2` guards stay.
No test requires the crash; add one that asserts success once upstream fixes it.

## Call Sites

| File | API |
|------|-----|
| `lib/xcsoar_/flightpath.py` | `Flight()`, `setQNH()`, `path()`, `reduce()` |
| `lib/xcsoar_/analysis.py` | `Flight()`, `times()`, `analyse()` |
| `api/views/flights.py` | `Flight()`, `setQNH()`, `path()`, `reduce()`, `Flight.encode()`, `xcsoar.encode()` |
| `api/views/tracking.py` | `Flight()`, `path()`, `reduce()`, `Flight.encode()`, `xcsoar.encode()` |
| `api/views/upload.py` | `xcsoar.encode()` |
| `model/airspace.py` | `Airspaces()`, `addPolygon()`, `optimise()`, `Flight()`, `setQNH()`, `findIntrusions()` |
