#!/usr/bin/env bash
# Auto-deploy for SkyLines — runs on prod via cron.
# Checks GitHub API (public) for new master commits with passing CI.
# Pulls sha-<short-sha> tagged image and deploys.
#
# Cron: */5 * * * * /opt/skylines/scripts/auto-deploy.sh >> /var/log/auto-deploy.log 2>&1

set -euo pipefail

DIR="/opt/skylines"
STATE="$DIR/.last-deployed-sha"
REPO="skylines-project/skylines"
IMAGE="ghcr.io/$REPO"

log() { echo "[$(date -u '+%H:%M:%S')] $*"; }

cd "$DIR"

# Get latest master SHA
LATEST=$(curl -s "https://api.github.com/repos/$REPO/commits/master" | \
    python3 -c "import sys,json; print(json.load(sys.stdin)['sha'])" 2>/dev/null || echo "")
[ -z "$LATEST" ] && { log "Can't reach GitHub"; exit 0; }

CURRENT=$(cat "$STATE" 2>/dev/null || echo "")
[ "$LATEST" = "$CURRENT" ] && exit 0

SHORT="${LATEST:0:7}"
log "New commit: $SHORT"

# Check CI status via check-runs API (public)
CI_STATUS=$(curl -s "https://api.github.com/repos/$REPO/commits/$LATEST/check-runs" | \
    python3 -c "
import sys, json
data = json.load(sys.stdin)
runs = data.get('check_runs', [])
# Find the CI workflow run
for r in runs:
    if r.get('name') == 'CI':
        print(r.get('status', '') + '/' + str(r.get('conclusion', '')))
        break
else:
    print('unknown')
" 2>/dev/null || echo "unknown")

if [ "$CI_STATUS" != "completed/success" ]; then
    log "CI not ready: $CI_STATUS — will retry"
    exit 0
fi

# Check for migrations
git fetch origin master --quiet 2>/dev/null || true
if git log --name-only --pretty=format:"" -3 origin/master 2>/dev/null | grep -q "migrations/versions/"; then
    log "Migrations detected — skipping (manual deploy required)"
    echo "$LATEST" > "$STATE"
    exit 0
fi

# Pull image tagged with short SHA
TAG="sha-$SHORT"
log "Pulling $IMAGE:$TAG"
if ! docker pull "$IMAGE:$TAG" 2>&1 | tail -1; then
    log "Pull failed — will retry"
    exit 0
fi

DIGEST=$(docker inspect "$IMAGE:$TAG" --format '{{index .RepoDigests 0}}' | cut -d'@' -f2)
log "Digest: $DIGEST"

# Deploy
sed -i "s|SKYLINES_IMAGE=.*|SKYLINES_IMAGE=$IMAGE@$DIGEST|" .env
docker compose -f docker-compose.prod.yml pull api worker tracking cleanup 2>&1 | tail -2
docker compose -f docker-compose.prod.yml up -d 2>&1 | tail -3

echo "$LATEST" > "$STATE"

# Verify
sleep 10
CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 https://skylines.aero/ || echo "000")
log "Deploy done — HTTP $CODE"
[ "$CODE" != "200" ] && exit 1
