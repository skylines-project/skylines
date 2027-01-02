# Postgres 12 → 15 / PostGIS 2.5 → 3.3 Upgrade Runbook

## Overview

Upgrade production database from `postgis/postgis:12-2.5` to `postgis/postgis:15-3.3`.
Postgres 12 is EOL since Nov 2024. This upgrade is required before Kubernetes migration (#2764).

- **Database size:** ~31 GB total (23 GB `elevations` raster, ~8 GB actual data)
- **Estimated downtime:** 30-60 minutes

## Pre-upgrade checklist

- [ ] Announce maintenance window to users
- [ ] Verify latest backup exists in `/srv/skylines/dump/`
- [ ] Take a full backup including `elevations` (see step 1)
- [ ] Verify disk space: need ~35 GB free for new data directory
- [ ] Pull new image: `docker pull postgis/postgis:15-3.3`

## Upgrade procedure

### Step 1: Full backup (including elevations)

```bash
# On skylines-new (10.21.40.220)
# Full dump including elevations — this will be large (~20 GB compressed)
docker exec skylines-api-1 pg_dump \
  --host db --port 5432 --username skylines --dbname skylines \
  --format custom --file /tmp/full-backup.pre-upgrade.dump

# Copy to host
mkdir -p /srv/skylines/upgrade
chmod 777 /srv/skylines/upgrade
docker cp skylines-api-1:/tmp/full-backup.pre-upgrade.dump /srv/skylines/upgrade/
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

### Step 5: Restore data (excluding elevations first)

```bash
# Restore without elevations (raster needs special handling in PostGIS 3.x)
docker exec -i skylines-db-1 pg_restore \
  --username skylines --dbname skylines \
  --no-owner --no-privileges \
  --exclude-table=elevations \
  < /srv/skylines/upgrade/full-backup.pre-upgrade.dump
```

### Step 6: Handle elevations table

PostGIS 3.x moved raster to a separate `postgis_raster` extension. Options:

**Option A: Enable postgis_raster and restore elevations**

```bash
docker exec skylines-db-1 psql -U skylines -d skylines -c "CREATE EXTENSION IF NOT EXISTS postgis_raster;"
# Then restore elevations table separately
```

**Option B: Skip elevations, regenerate from SRTM**

- App treats missing elevations gracefully (returns None)
- Can regenerate incrementally or write import script
- Recommended for initial upgrade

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
