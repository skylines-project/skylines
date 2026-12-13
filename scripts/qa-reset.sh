#!/usr/bin/env bash
# Wipe and redeploy the SkyLines QA/staging environment on skylines-new.
#
# Usage:
#   ./scripts/qa-reset.sh [--wipe-db] [--image ghcr.io/skylines-project/skylines:sha-XXXX]
#
# Options:
#   --wipe-db   Also reset the QA database: stop db, replace /opt/skylines-qa/pgdata
#               with a fresh cluster and restore /root/qa-noelev.dump
#               (prod DB copy minus elevations). Without this flag the existing
#               QA database is kept.
#   --image X   Override SKYLINES_IMAGE in /opt/skylines-qa/.env for this deploy
#               (e.g. the sha- image CI built from a master commit, or :v0.3.0).
#
# Safety: this script refuses to run anywhere except /opt/skylines-qa and never
# touches the production skylines-* compose project.

set -euo pipefail

QA_DIR="${QA_DIR:-/opt/skylines-qa}"
DUMP_FILE="${DUMP_FILE:-/root/qa-noelev.dump}"
WIPE_DB=0
IMAGE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --wipe-db) WIPE_DB=1; shift ;;
    --image) IMAGE="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ "$QA_DIR" != "/opt/skylines-qa" ]]; then
  echo "refusing: QA_DIR must be /opt/skylines-qa" >&2; exit 2
fi
cd "$QA_DIR"

if [[ -n "$IMAGE" ]]; then
  sed -i "s|^SKYLINES_IMAGE=.*|SKYLINES_IMAGE=$IMAGE|" .env
  echo "SKYLINES_IMAGE -> $IMAGE"
fi

PGUSER_VALUE=$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)

if [[ "$WIPE_DB" == "1" ]]; then
  echo ">> wiping QA database (pgdata) and restoring $DUMP_FILE"
  docker compose down
  ts=$(date +%s)
  [[ -d pgdata ]] && mv pgdata "pgdata.bak-$ts"
  mkdir pgdata
  docker compose up -d db
  for _ in $(seq 1 30); do
    docker inspect skylines-qa-db-1 --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' 2>/dev/null | grep -q healthy && break
    sleep 5
  done
  docker cp "$DUMP_FILE" skylines-qa-db-1:/tmp/qa.dump
  nice -n 19 docker exec -i skylines-qa-db-1 \
    pg_restore -U "$PGUSER_VALUE" -d skylines --no-owner --no-privileges /tmp/qa.dump \
    || { echo "restore failed" >&2; exit 1; }
  echo ">> restore done; old pgdata kept at pgdata.bak-$ts"
else
  echo ">> keeping existing QA database"
  docker compose down
fi

echo ">> deploying QA stack"
docker compose pull --ignore-pull-failures || true
docker compose up -d

echo ">> waiting for health"
for svc in db redis api; do
  for _ in $(seq 1 30); do
    state=$(docker inspect "skylines-qa-$svc-1" --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' 2>/dev/null || echo missing)
    echo "  $svc: $state"
    [[ "$state" == *running* && ( "$state" != *health* || "$state" == *healthy* ) ]] && break
    sleep 5
  done
done

echo ">> smoke check"
code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8880/api/version || true)
echo "GET /api/version via caddy (127.0.0.1:8880) -> HTTP $code"
curl -s http://127.0.0.1:8880/api/version || true
echo
echo ">> done. QA env at http://127.0.0.1:8880 (host-local), tracking udp 127.0.0.1:15597"
