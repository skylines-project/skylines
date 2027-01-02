#!/usr/bin/env bash
# Auto-deploy script for SkyLines production.
# Checks for new images on GHCR and deploys if CI passed and no migrations.
#
# Install as cron job on prod server:
#   */5 * * * * /opt/skylines/scripts/auto-deploy.sh >> /var/log/skylines-auto-deploy.log 2>&1
#
# Environment:
#   SKYLINES_DIR  - Path to repo (default: /opt/skylines)
#   CHECK_MIGRATIONS - Set to 1 to skip deploys when migrations detected (default: 1)

set -euo pipefail

readonly SKYLINES_DIR="${SKYLINES_DIR:-/opt/skylines}"
readonly IMAGE_REGISTRY="ghcr.io/skylines-project/skylines"
readonly STATE_FILE="${SKYLINES_DIR}/.last-deployed-digest"
readonly CHECK_MIGRATIONS="${CHECK_MIGRATIONS:-1}"

log() {
    echo "[$(date -u '+%Y-%m-%d %H:%M:%S UTC')] $*"
}

die() {
    log "ERROR: $*"
    exit 1
}

# Get currently deployed digest
get_current_digest() {
    if [ -f "$STATE_FILE" ]; then
        cat "$STATE_FILE"
    else
        grep "SKYLINES_IMAGE=" "${SKYLINES_DIR}/.env" 2>/dev/null | cut -d'@' -f2 || echo ""
    fi
}

# Get latest image digest from GHCR
get_latest_digest() {
    # Use Docker to inspect the latest master image
    # This requires docker to be logged in to GHCR
    docker buildx imagetools inspect "${IMAGE_REGISTRY}:master" --format '{{json .Manifest}}' 2>/dev/null | \
        python3 -c "import sys,json; print(json.load(sys.stdin)['digest'])" 2>/dev/null || \
    skopeo inspect "docker://${IMAGE_REGISTRY}:master" --format '{{.Digest}}' 2>/dev/null || \
    echo ""
}

# Check if the latest master commit has migrations
has_migrations() {
    local sha="$1"
    cd "$SKYLINES_DIR"
    git fetch origin master --quiet 2>/dev/null || return 0
    if git log --name-only --pretty=format:"" -5 "origin/master" 2>/dev/null | grep -q "migrations/versions/"; then
        return 0  # has migrations
    fi
    return 1  # no migrations
}

main() {
    log "Checking for updates..."

    cd "$SKYLINES_DIR"

    # Get current and latest digests
    CURRENT=$(get_current_digest)
    LATEST=$(get_latest_digest)

    if [ -z "$LATEST" ]; then
        log "Could not fetch latest digest — skipping"
        exit 0
    fi

    log "Current: ${CURRENT:-none}"
    log "Latest:  $LATEST"

    if [ "$CURRENT" = "$LATEST" ]; then
        log "Already up to date"
        exit 0
    fi

    # Check for migrations if enabled
    if [ "$CHECK_MIGRATIONS" = "1" ]; then
        git fetch origin master --quiet 2>/dev/null || true
        if git log --name-only --pretty=format:"" -3 origin/master 2>/dev/null | grep -q "migrations/versions/"; then
            log "Migrations detected in recent commits — skipping auto-deploy"
            log "Manual deploy required. Check: git log --name-only origin/master -3"
            exit 0
        fi
    fi

    log "New image available — deploying $LATEST"

    # Sync config files from repo
    git fetch origin master --quiet 2>/dev/null || true
    git checkout origin/master -- docker-compose.prod.yml docker/Caddyfile.prod 2>/dev/null || true

    # Run deploy script
    if [ -f "${SKYLINES_DIR}/scripts/deploy.sh" ]; then
        "${SKYLINES_DIR}/scripts/deploy.sh" "$LATEST"
    else
        # Fallback: manual deploy
        sed -i "s|SKYLINES_IMAGE=.*|SKYLINES_IMAGE=${IMAGE_REGISTRY}@${LATEST}|" "${SKYLINES_DIR}/.env"
        docker compose -f docker-compose.prod.yml pull api worker tracking cleanup
        docker compose -f docker-compose.prod.yml up -d
    fi

    # Save state
    echo "$LATEST" > "$STATE_FILE"

    # Verify
    sleep 10
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 https://skylines.aero/ || echo "000")
    if [ "$HTTP_CODE" = "200" ]; then
        log "Deploy verified — site is up (HTTP $HTTP_CODE)"
    else
        log "WARNING: Deploy verification failed (HTTP $HTTP_CODE)"
        exit 1
    fi
}

main "$@"
