# SRTM Elevation Data

SkyLines uses SRTM (Shuttle Radar Topography Mission) elevation data for
terrain display and flight analysis. The data is stored in a PostGIS `elevations`
raster table.

## Data Source

The scripts download SRTM3 tiles from [Viewfinder Panoramas](https://viewfinderpanoramas.org/),
which provides void-filled, corrected DEM data at 3 arc-second (~90m) resolution.

The tile list in `tiles.txt` covers most land areas worldwide.

## Prerequisites

- **wget** — for downloading tiles
- **unzip** — for extracting archives
- **PostgreSQL 10+** with **PostGIS 2.5+** (raster support enabled)
- **raster2pgsql** — PostGIS raster loader (part of the `postgis` package)
- Database with PostGIS raster extension: `CREATE EXTENSION postgis_raster;`

Debian/Ubuntu:

```bash
apt-get install wget unzip postgis postgresql-14-postgis-3
```

## Disk Space Requirements

| Component | Size |
|-----------|------|
| Downloaded ZIPs (`downloads/`) | ~8 GB |
| Extracted HGT files (`unzipped/`) | ~15 GB |
| PostgreSQL table | ~23 GB |
| **Total** | **~46 GB** (or ~31 GB if ZIPs are deleted after extraction) |

## Full Import (all tiles)

Run from this directory:

```bash
# 1. Download all tiles (~8 GB, may take several hours)
./download.sh

# 2. Extract HGT files from ZIPs (~15 GB)
./extract.sh

# 3. Import into PostGIS (requires PGHOST, PGUSER, PGPASSWORD, or ~/.pgpass)
./import.sh
```

The `import.sh` script creates/appends to the `elevations` table using
`raster2pgsql -a -e -s 4326 -t 100x100`, which tiles each HGT file into
100×100 pixel chunks for efficient spatial queries.

## Partial Import (single region)

For local development or testing, download only the tiles covering your region
of interest.

Tile naming follows a grid scheme:
- **A–S** rows cover 60°N to 60°S (each row spans 4° latitude)
- **01–60** columns cover 180°W to 180°E (each column spans 6° longitude)
- **SA–SK** rows cover Antarctica

Example for the Alps (tiles covering roughly 46°N–48°N, 6°E–16°E):

```bash
mkdir -p downloads unzipped

# Download only the needed tiles
wget -P downloads https://viewfinderpanoramas.org/dem3/L32.zip
wget -P downloads https://viewfinderpanoramas.org/dem3/L33.zip
wget -P downloads https://viewfinderpanoramas.org/dem3/L34.zip

# Extract and import
./extract.sh
./import.sh
```

## Docker Usage

Inside a container, ensure the database connection environment is set:

```bash
export PGHOST=db PGUSER=skylines PGPASSWORD=... PGDATABASE=skylines

# Either run scripts directly
./download.sh && ./extract.sh && ./import.sh

# Or import from a host-mounted directory
raster2pgsql -a -e -s 4326 -t 100x100 /path/to/hgt/*.hgt elevations | psql
```

For Docker Compose deployments, bind-mount elevation files and run a one-off
container:

```bash
docker compose run --rm -v /host/path/to/unzipped:/data api \
  sh -c 'raster2pgsql -a -e -s 4326 -t 100x100 /data/*.hgt elevations | psql'
```

See `docs/DEPLOY.docker.md` for complete deployment instructions.

## What Works Without Elevation Data

SkyLines operates without elevation data, but the following features are
degraded or unavailable:

- **Terrain display** — map shows blank terrain
- **Flight analysis** — ground clearance and terrain-relative altitude
  calculations are skipped

Flights can still be uploaded, viewed, and shared.

## Troubleshooting

**"raster2pgsql: command not found"**
Install the PostGIS package for your distribution. On Debian/Ubuntu:
`apt-get install postgis`

**"ERROR: type raster does not exist"**
Enable the raster extension: `CREATE EXTENSION postgis_raster;`

**"ERROR: permission denied for table elevations"**
Grant permissions: `GRANT ALL ON TABLE elevations TO your_user;`

## References

- Viewfinder Panoramas: https://viewfinderpanoramas.org/
- SRTM documentation: https://www.earthdata.nasa.gov/data/instruments/srtm
- PostGIS Raster: https://postgis.net/docs/RT_reference.html
