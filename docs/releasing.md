# Releasing SkyLines

## Versioning Policy

SkyLines uses [Semantic Versioning](https://semver.org/) starting at `v0.2.0`:

- **Major** (`X.0.0`): Breaking API or data changes
- **Minor** (`0.X.0`): New features, backwards-compatible
- **Patch** (`0.0.X`): Bug fixes, backwards-compatible

The `v1.0.0` release is reserved for after privacy and security hardening milestones are complete.

## Release Checklist

1. **Bump version** in both files (must match):
   - `skylines/__about__.py`: `__version__ = "X.Y.Z"`
   - `ember/package.json`: `"version": "X.Y.Z"`

2. **Update `CHANGELOG.md`**: move items from the Unreleased / upcoming section
   into a new `## [X.Y.Z] - YYYY-MM-DD` release heading. Keep the tone
   pilot-facing (what users and self-hosters notice); skip internal CI/tooling churn.

3. **Commit and push** to `master`:

   ```bash
   git add skylines/__about__.py ember/package.json CHANGELOG.md
   git commit -m "Release: Bump version to X.Y.Z"
   git push origin master
   ```

4. **Verify release candidate against a production database copy** (required gate):
   - Run the release candidate (built from `master`) against a fresh copy of the production database
   - Execute `alembic upgrade head` and verify migrations succeed
   - Run cleanup/maintenance jobs if applicable
   - Perform API and UI smoke tests

   **Security/GDPR guardrails:**
   - Keep the prod DB clone strictly on the trusted host (never in CI, laptops, or shared artifacts)
   - Run verification with outbound side effects disabled: set `MAIL_SUPPRESS_SEND=True` or use a dummy SMTP server, and disable WeGlide upload so real users cannot be emailed or duplicate flights pushed
   - Drop the scratch DB copy immediately after verification passes

   **Preparing the production database copy (slim clone, from v0.4.0):**

   Use a read-only `pg_dump` of production that leaves out the `elevations` raster
   data. Do not use `pg_basebackup`: the physical clone is about 31 GB, while the
   dump is about 4.0 GB and restores to an 8.3 GB database. Run everything on the
   trusted host (`skylines-new`). Never run `docker exec` with `timeout`,
   `bash -c` background children, or other long-running children inside the
   production database container (`skylines-db-1`, where Postgres is PID 1).

   1. **Disk check.** Require free space on `/` of at least twice the expected
      dump size plus the restored database (dump about 4.0 GB, restored about
      9 GB, so keep at least 20 GB free):

      ```bash
      df -h /
      ```

   2. **Dump.** Run `pg_dump` in a one-off container on the production network,
      with `--log-driver none`, and write the dump to a file. Never stream dump
      data to stdout, because the default json-file log driver stores it (see
      #2739). Read the password from the production container environment into a
      mode-600 env file, and delete that file afterwards. Do not print it.

      ```bash
      install -d -m 700 /opt/skylines-qa/slim
      (
        umask 077
        docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' skylines-db-1 \
          | sed -n 's/^POSTGRES_PASSWORD=/PGPASSWORD=/p' > /opt/skylines-qa/slim/.pgenv
        echo "PGHOST=skylines-db-1" >> /opt/skylines-qa/slim/.pgenv

        nice -n 19 ionice -c 2 -n 7 docker run --rm --name qa-slim-pgdump \
          --log-driver none --network skylines_default \
          --env-file /opt/skylines-qa/slim/.pgenv \
          -v /opt/skylines-qa/slim:/dump \
          --entrypoint pg_dump postgis/postgis:12-2.5 \
          -U skylines -d skylines -Fc --exclude-table-data=public.elevations \
          -f /dump/qa-slim-noelev.dump
        rm -f /opt/skylines-qa/slim/.pgenv
      )
      ```

      Reference run (2026-12-29): 4,261,518,269 bytes in 374 s.

   3. **Network isolation.** The standing QA/staging Compose project lives under
      `/opt/skylines-qa` (project name `skylines-qa`). Ops pins the `default`
      network subnet to `10.250.18.0/24` in both
      `/opt/skylines-qa/docker-compose.qa.yml` and
      `/opt/skylines-qa/docker-compose.yml` (production uses `172.19.0.0/16`) so
      `qa-reset.sh`'s `docker compose down` / `up` recreates
      `skylines-qa_default` with the same CIDR (the bridge id still changes):

      ```yaml
      networks:
        default:
          ipam:
            config:
              - subnet: 10.250.18.0/24
      ```

      Ensure the network exists (from `/opt/skylines-qa`):

      ```bash
      docker compose -p skylines-qa --env-file .env -f repo/docker-compose.prod.yml \
        -f docker-compose.qa.yml config | grep '^name: skylines-qa$'
      docker compose -p skylines-qa --env-file .env -f repo/docker-compose.prod.yml \
        -f docker-compose.qa.yml up --no-start
      ```

      Then apply isolation **before** running `scripts/qa-reset.sh`:

      ```bash
      SUBNET=10.250.18.0/24
      BR=br-$(docker network inspect -f '{{.Id}}' skylines-qa_default | cut -c1-12)
      nft -f - <<EOF
      table inet qa_isolation {
        chain input {
          type filter hook input priority -10; policy accept;
          ct state established,related accept
          ip saddr 10.250.18.0/24 drop
        }
        chain forward {
          type filter hook forward priority -10; policy accept;
          ct state established,related accept
          ip saddr 10.250.18.0/24 drop
        }
      }
      EOF
      sysctl -w net.ipv4.conf.$BR.forwarding=0
      ```

      The `established,related` rule comes before the drops, so connections from
      the host to QA (for example `127.0.0.1:8880`) still work. Check isolation
      from a throwaway container on `skylines-qa_default`: connecting to the
      production database (`skylines_default` address, port 5432) and to the
      internet must time out.

   4. **Side effects.** These must already be in the host `.env` and Compose files
      under `/opt/skylines-qa/` (not in this repo) **before** running
      `scripts/qa-reset.sh`, because `--wipe-db` starts the full app stack.
      Disable outbound email and WeGlide as described above
      (`SMTP_SERVER=127.0.0.1`, WeGlide hosts pointed at `127.0.0.1`), bind HTTP
      and UDP to `127.0.0.1`, and keep `files_data` pinned to the QA-only volume
      `skylines-qa_files_data`.

   5. **Restore via `scripts/qa-reset.sh`.** That script is the single QA entry
      point: from `/opt/skylines-qa` it runs
      `docker compose -p skylines-qa --env-file .env -f repo/docker-compose.prod.yml -f docker-compose.qa.yml`
      (the `-p` is required so Compose does not derive the project name from
      `repo/`; `--env-file .env` is required so Compose loads `/opt/skylines-qa/.env`
      rather than `repo/.env`), deletes `pgdata` when `--wipe-db` is set, and restores
      `$DUMP_FILE` (required with `--wipe-db`; no default). Pass the slim dump
      and `--wipe-db`:

      ```bash
      DUMP_FILE=/opt/skylines-qa/slim/qa-slim-noelev.dump \
        ./scripts/qa-reset.sh --wipe-db
      ```

      Reference runs: about 354 s and 509 s for the restore. The restore should
      finish without errors; the script stops if `pg_restore` reports any. It
      restores with `--no-privileges`, and the fresh cluster has no `mapserver`
      role, so the `migrate` step (`manage.py db grant_mapserver`) still has to
      create it and grant access before mapserver starts.

   6. **Re-apply isolation after restore.** `qa-reset.sh --wipe-db` recreates
      `skylines-qa_default` twice (`down`, `up -d db`, then `down`, `up -d`), so
      the bridge id changes and a missing pin could also change the subnet. After
      the script finishes, re-read **both** `SUBNET` and `BR` from the live
      network, delete and re-apply the nft table with
      `ip saddr 10.250.18.0/24 drop`, re-run `sysctl`, confirm the live subnet
      equals `10.250.18.0/24`, and repeat the throwaway-container timeout check
      (prod DB port 5432 and the internet must time out) before using the stack:

      ```bash
      PINNED_SUBNET=10.250.18.0/24
      SUBNET=$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}}{{end}}' skylines-qa_default)
      BR=br-$(docker network inspect -f '{{.Id}}' skylines-qa_default | cut -c1-12)
      test "$SUBNET" = "$PINNED_SUBNET"
      nft delete table inet qa_isolation 2>/dev/null || true
      nft -f - <<EOF
      table inet qa_isolation {
        chain input {
          type filter hook input priority -10; policy accept;
          ct state established,related accept
          ip saddr 10.250.18.0/24 drop
        }
        chain forward {
          type filter hook forward priority -10; policy accept;
          ct state established,related accept
          ip saddr 10.250.18.0/24 drop
        }
      }
      EOF
      sysctl -w net.ipv4.conf.$BR.forwarding=0
      ```

   7. **Verify.** Compare row counts with production using plain
      `psql -U skylines -d skylines -Atc 'select count(*) from <table>'` on both
      databases: `flights`, `users`, `igc_files`, `tracking_sessions`, `clubs`
      and `flight_path_chunks` must match. `elevations` must exist and have 0
      rows. Check that `alembic_version` matches production, and record
      `pg_database_size('skylines')`.

   8. **Optional Alps elevation subset.** `elevations` holds PostGIS raster tiles
      (`rid integer`, `rast raster`, SRID 4326, 100x100 px, GiST index
      `idx_elevations_rast`). To test elevation lookups, copy only the Alps area
      (about lon 5.5-16.5, lat 43.5-48.5). Recreate `.pgenv` as in step 2 first,
      and delete it again afterwards. Export from a one-off container with
      `--log-driver none`, writing to a file. Streaming `COPY ... TO STDOUT` is
      safe here only because of `--log-driver none` and the shell redirect to a
      file (not the container log driver):

      ```bash
      docker run --rm --name qa-slim-alps --log-driver none --network skylines_default \
        --env-file /opt/skylines-qa/slim/.pgenv -v /opt/skylines-qa/slim:/dump \
        --entrypoint psql postgis/postgis:12-2.5 -U skylines -d skylines -Atc \
        "COPY (SELECT rid, rast FROM public.elevations WHERE ST_Intersects(rast, ST_MakeEnvelope(5.5, 43.5, 16.5, 48.5, 4326))) TO STDOUT" \
        > /opt/skylines-qa/slim/alps-elevations.copy

      docker exec -i skylines-qa-db-1 psql -U skylines -d skylines -v ON_ERROR_STOP=1 \
        -c "COPY public.elevations (rid, rast) FROM STDIN" < /opt/skylines-qa/slim/alps-elevations.copy
      docker exec skylines-qa-db-1 psql -U skylines -d skylines -Atc \
        "SELECT setval('public.elevations_rid_seq', (SELECT max(rid) FROM public.elevations))"
      rm -f /opt/skylines-qa/slim/.pgenv
      ```

      Reference run: 9,413 tiles, 323 MB, exported in 4 s and loaded in 7 s
      (121 MB in the clone).

   9. **Wipe after the verdict.** Do **not** run `docker compose down -v`: that
      removes the standing QA/staging env. `scripts/qa-reset.sh --wipe-db`
      deletes `pgdata` and restores `$DUMP_FILE`; it is not a post-verdict wipe.
      Stop the stack the same way the script does
      (`-p skylines-qa --env-file .env -f repo/docker-compose.prod.yml -f docker-compose.qa.yml`,
      no `-v`), then delete every prod-data copy:

      ```bash
      cd /opt/skylines-qa && \
        docker compose -p skylines-qa --env-file .env -f repo/docker-compose.prod.yml \
          -f docker-compose.qa.yml down
      rm -rf /opt/skylines-qa/pgdata /opt/skylines-qa/slim
      rm -f /root/qa-noelev.dump
      nft delete table inet qa_isolation
      # Must print nothing:
      find /opt/skylines-qa /root -maxdepth 2 \( -name '*.dump' -o -name 'pgdata*' \) 2>/dev/null
      df -h /
      ```

      Check that no `skylines_*` production volume was removed.

5. **Create and push an annotated tag**:

   ```bash
   git tag -a vX.Y.Z -m "SkyLines X.Y.Z"
   git push origin vX.Y.Z
   ```

6. **Wait for CI** to build and publish:
   - Docker image pushed to `ghcr.io/skylines-project/skylines:X.Y.Z`
   - GitHub Release created with auto-generated notes

## v0.4.0 Release Notes

The `migrate` service runs `db grant_mapserver` on every deploy, so the first
v0.4.0 deploy automatically revokes `CREATE ON SCHEMA public FROM PUBLIC`. The
QA prod-clone gate verifies this — run `\dn+ public` and confirm the access
privileges show `=U/skylines` (USAGE only, no C for CREATE on PUBLIC).

## Tag Protection

Protect `v*` tags via a GitHub tag ruleset to prevent accidental deletion or force-pushes:

1. Go to **Settings > Rules > Rulesets**
2. Create a new **Tag ruleset**
3. Set target pattern: `v*`
4. Enable: **Restrict deletions**, **Restrict force pushes**, **Require linear history**

## Production Deployments

Pin production deployments to immutable image references:

```yaml
# Preferred: digest-pinned (immutable)
image: ghcr.io/skylines-project/skylines@sha256:abc123...

# Alternative: short-SHA tag
image: ghcr.io/skylines-project/skylines:sha-abc1234
```

Avoid using `latest` or bare version tags in production as they are mutable.

### Deploy Script

Use `scripts/deploy.sh` for pull-based deployments:

```bash
./scripts/deploy.sh sha256:0123456789abcdef...
```

The script validates the digest format, pulls and verifies the image, rolls out
app services with health checks, restarts Caddy, and prints a rollback command.
Changes to `db` or `redis` configuration are not rolled out by the script and
need a planned restart in a maintenance window. See
[DEPLOY.docker.md](DEPLOY.docker.md#using-the-deploy-script-recommended) for
full usage.

For the v0.4.0 Celery 3 to Celery 5 switch, complete the
[queue drain runbook](DEPLOY.docker.md#celery-3-to-celery-5-cutover-v040)
**before** running the script. Otherwise old pickle jobs can be discarded.
