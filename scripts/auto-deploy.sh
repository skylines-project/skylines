#!/usr/bin/env bash
# Auto-deploy for SkyLines — runs on prod via cron.
# Compares latest GHCR image digest with deployed digest.
# Skips if migrations detected in recent commits.
#
# Cron: */5 * * * * /opt/skylines/scripts/auto-deploy.sh >> /var/log/auto-deploy.log 2>&1

set -euo pipefail

DIR="/opt/skylines"
STATE="$DIR/.last-deployed-digest"
IMAGE="ghcr.io/skylines-project/skylines"
REPO="skylines-project/skylines"

log() { echo "[$(date -u '+%H:%M:%S')] $*"; }

cd "$DIR"

# Get currently deployed digest
CURRENT=$(grep "SKYLINES_IMAGE=" .env 2>/dev/null | cut -d'@' -f2 || echo "")

# Pull latest and get its digest
docker pull "$IMAGE:latest" --quiet 2>/dev/null || { log "Pull failed"; exit 0; }
LATEST=$(docker inspect "$IMAGE:latest" --format '{{index .RepoDigests 0}}' | cut -d'@' -f2)

[ "$CURRENT" = "$LATEST" ] && exit 0

log "New image: $LATEST (was $CURRENT)"

# Check for migrations in recent master commits
git fetch origin master --quiet 2>/dev/null || true
if git log --name-only --pretty=format:"" -5 origin/master 2>/dev/null | grep -q "migrations/versions/"; then
    log "Migrations in recent commits — skipping (manual deploy required)"
    exit 0
fi

# Check CI passed for the commit this image was built from
# (latest tag is only updated on successful master CI)
log "Deploying $LATEST"

sed -i "s|SKYLINES_IMAGE=.*|SKYLINES_IMAGE=$IMAGE@$LATEST|" .env
docker compose -f docker-compose.prod.yml pull api worker tracking cleanup 2>&1 | tail -1
docker compose -f docker-compose.prod.yml up -d 2>&1 | tail -2

echo "$LATEST" > "$STATE"

sleep 10
CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 https://skylines.aero/ || echo "000")
log "Deploy done — HTTP $CODE"
[ "$CODE" != "200" ] && exit 1
