#!/usr/bin/env bash
# Wipe and redeploy the SkyLines QA/staging environment on skylines-new.
#
# Usage:
#   DUMP_FILE=/path/to/dump ./scripts/qa-reset.sh [--wipe-db] [--image ghcr.io/skylines-project/skylines:sha-XXXX]
#
# Options:
#   --wipe-db   Also reset the QA database: stop db, delete /opt/skylines-qa/pgdata,
#               create a fresh cluster and restore $DUMP_FILE (required; prod DB
#               copy minus elevations). Without this flag the existing QA
#               database is kept.
#   --image X   Override SKYLINES_IMAGE in /opt/skylines-qa/.env for this deploy
#               (e.g. the sha- image CI built from a master commit, or :v0.3.0).
#
# Safety: this script refuses to run anywhere except /opt/skylines-qa and never
# touches the production skylines-* compose project. Always pass -p skylines-qa:
# with -f, Compose would otherwise derive the project name from the first file's
# directory (repo/), which could collide with production.

set -euo pipefail

QA_DIR="${QA_DIR:-/opt/skylines-qa}"
DUMP_FILE="${DUMP_FILE:-}"
WIPE_DB=0
IMAGE=""
COMPOSE=(docker compose -p skylines-qa --env-file .env -f repo/docker-compose.prod.yml -f docker-compose.qa.yml)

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

# --env-file: with -f, Compose would load .env from repo/, not QA_DIR.
config_out=$("${COMPOSE[@]}" config) || exit $?
if ! printf '%s\n' "$config_out" | grep '^name: skylines-qa$' >/dev/null; then
  echo "refusing: compose project name is not skylines-qa" >&2
  exit 2
fi

if [[ -n "$IMAGE" ]]; then
  sed -i "s|^SKYLINES_IMAGE=.*|SKYLINES_IMAGE=$IMAGE|" .env
  echo "SKYLINES_IMAGE -> $IMAGE"
fi

PGUSER_VALUE=$(grep '^POSTGRES_USER=' .env | cut -d= -f2-)

if [[ "$WIPE_DB" == "1" ]]; then
  if [[ -z "$DUMP_FILE" ]]; then
    echo "DUMP_FILE is required with --wipe-db" >&2
    exit 2
  fi
  if [[ ! -f "$DUMP_FILE" ]]; then
    echo "DUMP_FILE not found: $DUMP_FILE" >&2
    exit 2
  fi
  echo ">> wiping QA database (pgdata) and restoring $DUMP_FILE"
  "${COMPOSE[@]}" down
  rm -rf pgdata
  mkdir pgdata
  "${COMPOSE[@]}" up -d db
  for _ in $(seq 1 30); do
    docker inspect skylines-qa-db-1 --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' 2>/dev/null | grep -q healthy && break
    sleep 5
  done
  docker cp "$DUMP_FILE" skylines-qa-db-1:/tmp/qa.dump
  nice -n 19 docker exec -i skylines-qa-db-1 \
    pg_restore -U "$PGUSER_VALUE" -d skylines --no-owner --no-privileges /tmp/qa.dump \
    || { echo "restore failed" >&2; exit 1; }
  docker exec skylines-qa-db-1 rm -f /tmp/qa.dump
  echo ">> restore done"
else
  echo ">> keeping existing QA database"
  "${COMPOSE[@]}" down
fi

echo ">> deploying QA stack"
"${COMPOSE[@]}" pull --ignore-pull-failures || true
"${COMPOSE[@]}" up -d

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
