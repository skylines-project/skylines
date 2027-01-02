# Postgres 12 → 15 / PostGIS 2.5 → 3.3 Upgrade Runbook

## Overview

Upgrade production database from `postgis/postgis:12-2.5` to `postgis/postgis:15-3.3`.
Postgres 12 is EOL since Nov 2024. This upgrade is required before Kubernetes migration (#2764).

- **Database size:** ~8 GB actual data (23 GB `elevations` raster excluded — regenerated from SRTM after upgrade)
- **Estimated downtime:** 15-30 minutes

## Pre-upgrade checklist

- [ ] Announce maintenance window to users
- [ ] Verify latest backup exists in `/srv/skylines/dump/`
- [ ] Create fresh backup: `docker exec skylines-api-1 python manage.py db backup`
- [ ] Verify disk space: need ~15 GB free for new data directory
- [ ] Pull new image: `docker pull postgis/postgis:15-3.3`

## Upgrade procedure

### Step 1: Full backup (excluding elevations)

```bash
# On skylines-new (10.21.40.220)
# Elevations are excluded — they will be regenerated from SRTM after upgrade.
# This keeps the backup small (~4 GB compressed vs ~20 GB with elevations).
docker exec skylines-api-1 python manage.py db backup

# Verify backup landed on host
ls -la /srv/skylines/dump/
```

### Step 2: Stop application

```bash
cd /opt/skylines
docker compose -f docker-compose.prod.yml stop api worker tracking cleanup caddy
```

### Step 3: Rename old data volume

```bash
# Stop and remove old db container (keep volume)
docker compose -f docker-compose.prod.yml stop db
docker compose -f docker-compose.prod.yml rm -f db

# Rename old volume for safety
docker volume rename skylines_postgres_data skylines_postgres_data_pg12_backup
```

### Step 4: Start new Postgres 15 container

```bash
# Update .env or compose to use new image (already done in PR)
# Start fresh db container
docker compose -f docker-compose.prod.yml up -d db

# Wait for healthy
docker compose -f docker-compose.prod.yml ps db
```

### Step 5: Restore data

```bash
# Restore from the backup created in Step 1.
# The backup already excludes elevations and tracking_fixes.
# Decompress and restore:
zstd -d /srv/skylines/dump/skylines-YYYYMMDD-HHMMSS.dump.zst -o /tmp/restore.dump
docker exec -i skylines-db-1 pg_restore \
  --username skylines --dbname skylines \
  --no-owner --no-privileges \
  < /tmp/restore.dump
rm /tmp/restore.dump
```

### Step 6: Handle elevations table

PostGIS 3.x moved raster to a separate `postgis_raster` extension. We skip
elevations in the migration and regenerate from SRTM source data afterward.
The app treats missing elevations gracefully (returns None for elevation
lookups). Flights can still be uploaded, viewed, and shared.

**During migration:** ensure `postgis_raster` extension exists so the
`elevations` table schema can be created empty:

```bash
docker exec skylines-db-1 psql -U skylines -d skylines -c "CREATE EXTENSION IF NOT EXISTS postgis_raster;"
```

**After migration:** regenerate elevation data using the existing `srtm/`
scripts. Source data is available at `https://mapgen-data.sigkill.ch/srtm3/`
(GeoTIFF) or via `srtm/download.sh` (HGT from viewfinderpanoramas.org).

```bash
# On skylines-new, from the skylines repo checkout:
cd srtm
./download.sh   # ~8 GB, several hours
./extract.sh    # ~15 GB
./import.sh     # loads into elevations table via raster2pgsql
```

See `srtm/README.md` for details. Import can also be done incrementally
for specific regions using the tile naming scheme documented there.

### Step 7: Run migrations

```bash
docker compose -f docker-compose.prod.yml up -d api
docker exec skylines-api-1 python manage.py db upgrade
```

### Step 8: Start remaining services

```bash
docker compose -f docker-compose.prod.yml up -d
```

### Step 9: Verify

```bash
# Check row counts match
docker exec skylines-db-1 psql -U skylines -d skylines -c "
  SELECT 'users' as table_name, count(*) FROM users
  UNION ALL SELECT 'flights', count(*) FROM flights
  UNION ALL SELECT 'igc_files', count(*) FROM igc_files
  UNION ALL SELECT 'elevations', count(*) FROM elevations;
"

# Check PostGIS version
docker exec skylines-db-1 psql -U skylines -d skylines -c "SELECT postgis_version();"

# Smoke test: curl the API
curl -s https://skylines.aero/api/flights | head -100
```

## Rollback procedure

If anything goes wrong:

```bash
cd /opt/skylines
docker compose -f docker-compose.prod.yml down

# Restore old volume
docker volume rm skylines_postgres_data
docker volume rename skylines_postgres_data_pg12_backup skylines_postgres_data

# Revert image in docker-compose.prod.yml to postgis/postgis:12-2.5
docker compose -f docker-compose.prod.yml up -d
```

## Post-upgrade cleanup

```bash
# After verifying everything works for 24-48 hours:
docker volume rm skylines_postgres_data_pg12_backup
rm -rf /srv/skylines/upgrade/
```

## References

- Issue: #2623 (Post-cutover security hardening and Postgres/PostGIS upgrade)
- Blocked by: nothing
- Blocks: #2764 (Kubernetes migration), #2656 (DB performance tuning)
