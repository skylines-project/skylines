#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -d unzipped ]] || [[ -z "$(ls -A unzipped/*.hgt 2>/dev/null)" ]]; then
    echo "Error: No HGT files found in unzipped/. Run ./extract.sh first." >&2
    exit 1
fi

if ! command -v raster2pgsql >/dev/null 2>&1; then
    echo "Error: raster2pgsql not found. Install postgis package." >&2
    exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
    echo "Error: psql not found. Install postgresql-client package." >&2
    exit 1
fi

echo "Importing HGT files into PostGIS elevations table..."
echo "This may take a while depending on the number of tiles."

raster2pgsql -a -e -s 4326 -t 100x100 unzipped/*.hgt elevations | psql

echo "Import complete."
