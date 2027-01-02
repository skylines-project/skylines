#!/usr/bin/env bash
# Simple auto-deploy for SkyLines — runs on prod via cron.
# Uses GitHub API (public, no auth) + GHCR public image tags.
#
# Cron: */5 * * * * /opt/skylines/scripts/auto-deploy.sh >> /var/log/auto-deploy.log 2>&1

set -euo pipefail

DIR="/opt/skylines"
STATE="$DIR/.last-deployed-sha"
REPO="skylines-project/skylines"
IMAGE="ghcr.io/$REPO"

log() { echo "[$(date -u '+%H:%M:%S')] $*"; }

cd "$DIR"

# Get latest master SHA from GitHub API (public, no auth)
LATEST=$(curl -s "https://api.github.com/repos/$REPO/commits/master" | \
    python3 -c "import sys,json; print(json.load(sys.stdin)['sha'])" 2>/dev/null || echo "")
[ -z "$LATEST" ] && { log "Can't reach GitHub"; exit 0; }

CURRENT=$(cat "$STATE" 2>/dev/null || echo "")
[ "$LATEST" = "$CURRENT" ] && exit 0

log "New commit: ${LATEST:0:7}"

# Check for migrations
git fetch origin master --quiet 2>/dev/null || true
if git log --name-only --pretty=format:"" -3 origin/master 2>/dev/null | grep -q "migrations/versions/"; then
    log "Migrations detected — skipping (manual deploy required)"
    echo "$LATEST" > "$STATE"
    exit 0
fi

# Pull image tagged with commit SHA (CI pushes sha-<sha> tags)
SHA_TAG="sha-${LATEST:0:7}"
log "Pulling $IMAGE:$SHA_TAG"
if ! docker pull "$IMAGE:$SHA_TAG" --quiet 2>&1; then
    log "Image not ready yet (CI may still be running) — will retry"
    exit 0
fi

DIGEST=$(docker inspect "$IMAGE:$SHA_TAG" --format '{{index .RepoDigests 0}}' | cut -d'@' -f2)
log "Digest: $DIGEST"

# Deploy
sed -i "s|SKYLINES_IMAGE=.*|SKYLINES_IMAGE=$IMAGE@$DIGEST|" .env
docker compose -f docker-compose.prod.yml pull api worker tracking cleanup --quiet 2>&1
docker compose -f docker-compose.prod.yml up -d --quiet 2>&1

echo "$LATEST" > "$STATE"

# Verify
sleep 10
CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 https://skylines.aero/ || echo "000")
log "Deploy done — HTTP $CODE"
[ "$CODE" != "200" ] && exit 1
