# Postgres 12 → 15 / PostGIS 2.5 → 3.3 Upgrade Runbook

## Overview

Upgrade production database from `postgis/postgis:12-2.5` to `postgis/postgis:15-3.3`.
Postgres 12 is EOL since Nov 2024. This upgrade is required before Kubernetes migration (#2764).

- **Database size:** ~8 GB actual data (23 GB `elevations` raster excluded — regenerated from SRTM after upgrade)
- **Actual downtime:** ~20 minutes (executed 2027-01-02)

## Lessons learned (from 2027-01-02 migration)

1. **pg_dump/pg_restore version compatibility is strict.** The backup command uses
   pg_dump 17 (from the api container's postgresql-client), which creates format 1.16
   dumps. pg_restore 15 cannot read format 1.16, and pg_restore 17 emits
   `SET transaction_timeout` which PG15 rejects. **Solution:** start the old PG12
   container temporarily and use pg_dump 15 (from the new PG15 container) to create
   a compatible dump directly from the PG12 source.

2. **Excluded tables need manual creation.** `tracking_fixes` and `elevations` are
   excluded from backups. After restore, they must be created via `db.create_all()`
   with explicit `import skylines.model` (models are not auto-imported by `create_app()`).

3. **`docker volume rename` does not exist** in older Docker versions. Use `mv` on
   `/var/lib/docker/volumes/` + `docker volume rm` to clean up metadata.

4. **`postgis_raster` extension** must be created before the `elevations` table
   can exist (PostGIS 3.x moved raster to a separate extension).

## Pre-upgrade checklist

- [ ] Announce maintenance window to users
- [ ] Verify latest backup exists in `/srv/skylines/dump/`
- [ ] Verify disk space: need ~15 GB free for new data directory + ~35 GB for old volume backup
- [ ] Pull new image: `docker pull postgis/postgis:15-3.3`
- [ ] Record pre-upgrade row counts for verification

## Upgrade procedure

### Step 1: Record pre-upgrade row counts

```bash
docker exec skylines-db-1 psql -U skylines -d skylines -t -c "
SELECT 'users' as t, count(*) FROM users
UNION ALL SELECT 'flights', count(*) FROM flights
UNION ALL SELECT 'igc_files', count(*) FROM igc_files
UNION ALL SELECT 'airspace', count(*) FROM airspace
ORDER BY t;"
```

### Step 2: Stop application

```bash
cd /opt/skylines
docker compose -f docker-compose.prod.yml stop api worker tracking cleanup caddy
```

### Step 3: Stop old DB and preserve data volume

```bash
docker compose -f docker-compose.prod.yml stop db
docker compose -f docker-compose.prod.yml rm -f db

# Rename old volume directory (docker volume rename does not exist)
mv /var/lib/docker/volumes/skylines_postgres_data \
   /var/lib/docker/volumes/skylines_postgres_data_pg12_backup
docker volume rm skylines_postgres_data  # cleans up metadata
```

### Step 4: Update compose and start new Postgres 15 container

```bash
# Update image in docker-compose.prod.yml
sed -i 's|postgis/postgis:12-2.5|postgis/postgis:15-3.3|' docker-compose.prod.yml

docker compose -f docker-compose.prod.yml up -d db
# Wait for healthy
docker compose -f docker-compose.prod.yml ps db
```

### Step 5: Migrate data via temporary PG12 container

**Do NOT use the existing backup** — it was created with pg_dump 17 and is
incompatible with pg_restore 15. Instead, start the old PG12 container
temporarily and dump with PG15's pg_dump:

```bash
# Start old PG12 container on the same network
PGPASSWORD=$(grep POSTGRES_PASSWORD .env | cut -d= -f2)
docker run -d --name skylines-db-old --network skylines_default \
  -v skylines_postgres_data_pg12_backup:/var/lib/postgresql/data \
  -e POSTGRES_USER=skylines -e POSTGRES_PASSWORD=$PGPASSWORD \
  -e POSTGRES_DB=skylines postgis/postgis:12-2.5

# Wait for ready
docker exec skylines-db-old pg_isready -U skylines -d skylines

# Dump from PG12 using PG15's pg_dump (compatible), excluding transient tables
docker exec -e PGPASSWORD=$PGPASSWORD skylines-db-1 pg_dump \
  --host skylines-db-old --username skylines --dbname skylines \
  --format custom --file /tmp/pg15-compat.dump \
  --exclude-table elevations --exclude-table tracking_fixes \
  --exclude-table 'tracking_fixes_*'

# Copy dump to host
docker cp skylines-db-1:/tmp/pg15-compat.dump /srv/skylines/dump/pg15-compat.dump

# Stop and remove old PG12 container
docker stop skylines-db-old && docker rm skylines-db-old
```

### Step 6: Restore into new PG15 database

```bash
docker cp /srv/skylines/dump/pg15-compat.dump skylines-db-1:/tmp/restore.dump
docker exec -e PGPASSWORD=$PGPASSWORD skylines-db-1 pg_restore \
  --username skylines --dbname skylines \
  --no-owner --no-privileges /tmp/restore.dump

# Expected: ~165 errors about constraints already existing (from postgis initdb)
# Verify row counts match pre-upgrade counts
```

### Step 7: Create excluded tables

```bash
# Create postgis_raster extension for elevations table
docker exec skylines-db-1 psql -U skylines -d skylines \
  -c "CREATE EXTENSION IF NOT EXISTS postgis_raster;"

# Create missing tables (tracking_fixes, elevations) via SQLAlchemy
docker exec skylines-api-1 python -c "
import skylines.model
from skylines.app import create_app
from skylines.database import db
app = create_app()
with app.app_context():
    db.create_all()
"
```

### Step 8: Start all services

```bash
docker compose -f docker-compose.prod.yml up -d
```

### Step 9: Verify

```bash
# Check row counts match pre-upgrade
docker exec skylines-db-1 psql -U skylines -d skylines -t -c "
SELECT 'users' as t, count(*) FROM users
UNION ALL SELECT 'flights', count(*) FROM flights
UNION ALL SELECT 'igc_files', count(*) FROM igc_files
UNION ALL SELECT 'airspace', count(*) FROM airspace
ORDER BY t;"

# Check versions
docker exec skylines-db-1 psql -U skylines -d skylines -c "SELECT version();"
docker exec skylines-db-1 psql -U skylines -d skylines -c "SELECT postgis_version();"

# Check container health
docker compose -f docker-compose.prod.yml ps

# Smoke test
docker logs skylines-api-1 --tail 10
docker logs skylines-tracking-1 --tail 10
curl -s -o /dev/null -w "%{http_code}" https://skylines.aero/
```

### Step 10: Regenerate elevations from SRTM

```bash
# On skylines-new, from the skylines repo checkout:
cd srtm
./download.sh   # ~8 GB, several hours
./extract.sh    # ~15 GB
./import.sh     # loads into elevations table via raster2pgsql
```

Source data: `https://mapgen-data.sigkill.ch/srtm3/` (GeoTIFF) or
`srtm/download.sh` (HGT from viewfinderpanoramas.org). See `srtm/README.md`.

App degrades gracefully without elevations — flights work, terrain display
and ground-clearance analysis are skipped until import completes.

## Rollback procedure

If anything goes wrong:

```bash
cd /opt/skylines
docker compose -f docker-compose.prod.yml down

# Restore old volume
rm -rf /var/lib/docker/volumes/skylines_postgres_data
mv /var/lib/docker/volumes/skylines_postgres_data_pg12_backup \
   /var/lib/docker/volumes/skylines_postgres_data

# Revert image in docker-compose.prod.yml
sed -i 's|postgis/postgis:15-3.3|postgis/postgis:12-2.5|' docker-compose.prod.yml

docker compose -f docker-compose.prod.yml up -d
```

## Post-upgrade cleanup

```bash
# After verifying everything works for 24-48 hours:
rm -rf /var/lib/docker/volumes/skylines_postgres_data_pg12_backup
rm -f /srv/skylines/dump/pg15-compat.dump
```

## References

- Issue: #2623 (Post-cutover security hardening and Postgres/PostGIS upgrade)
- Blocks: #2764 (Kubernetes migration), #2656 (DB performance tuning)
- Executed: 2027-01-02, downtime ~20 minutes
