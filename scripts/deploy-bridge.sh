#!/usr/bin/env bash
# Auto-deploy bridge for SkyLines.
# Runs on a machine with both `gh` auth and SSH access to prod.
# Checks for new master commits, gets CI digest, deploys if no migrations.
#
# Install as cron job:
#   */5 * * * * /home/folken/git/skylines/scripts/deploy-bridge.sh >> /tmp/deploy-bridge.log 2>&1
#
# Requirements: gh authenticated, SSH key for root@10.21.40.220

set -euo pipefail

readonly REPO="/home/folken/git/skylines"
readonly PROD_HOST="root@10.21.40.220"
readonly PROD_DIR="/opt/skylines"
readonly STATE_FILE="/tmp/skylines-last-deployed-sha"

log() { echo "[$(date -u '+%Y-%m-%d %H:%M:%S UTC')] $*"; }

main() {
    cd "$REPO"
    git fetch origin master --quiet

    # Get latest master SHA
    LATEST_SHA=$(git rev-parse origin/master)
    CURRENT_SHA=$(cat "$STATE_FILE" 2>/dev/null || echo "")

    if [ "$LATEST_SHA" = "$CURRENT_SHA" ]; then
        exit 0  # Already deployed
    fi

    log "New master commit: ${LATEST_SHA:0:7} (was ${CURRENT_SHA:0:7})"

    # Check for migrations in new commits
    if [ -n "$CURRENT_SHA" ]; then
        if git log --name-only --pretty=format:"" "${CURRENT_SHA}..${LATEST_SHA}" 2>/dev/null | grep -q "migrations/versions/"; then
            log "Migrations detected — skipping auto-deploy"
            log "Manual deploy required for ${LATEST_SHA:0:7}"
            # Update state to avoid repeated alerts
            echo "$LATEST_SHA" > "$STATE_FILE"
            exit 0
        fi
    fi

    # Wait for CI to complete on this SHA
    log "Waiting for CI on ${LATEST_SHA:0:7}..."
    for i in $(seq 1 60); do
        STATUS=$(gh run list --branch master --limit 5 --json status,conclusion,headSha \
            -q ".[] | select(.headSha == \"$LATEST_SHA\") | .status" 2>/dev/null | head -1)
        if [ "$STATUS" = "completed" ]; then
            break
        fi
        sleep 10
    done

    CONCLUSION=$(gh run list --branch master --limit 5 --json status,conclusion,headSha \
        -q ".[] | select(.headSha == \"$LATEST_SHA\") | .conclusion" 2>/dev/null | head -1)

    if [ "$CONCLUSION" != "success" ]; then
        log "CI did not succeed (conclusion: $CONCLUSION) — skipping"
        exit 0
    fi

    # Get image digest from CI run
    RUN_ID=$(gh run list --branch master --limit 5 --json databaseId,headSha \
        -q ".[] | select(.headSha == \"$LATEST_SHA\") | .databaseId" 2>/dev/null | head -1)

    DIGEST=$(gh run view "$RUN_ID" --log 2>&1 | grep "IMAGE_DIGEST:" | tail -1 | sed 's/.*IMAGE_DIGEST: //' | tr -d '[:space:]')

    if [ -z "$DIGEST" ]; then
        log "Could not find image digest — skipping"
        exit 0
    fi

    log "Deploying $DIGEST"

    # Sync config files and deploy
    scp -o StrictHostKeyChecking=no -q \
        "$REPO/docker-compose.prod.yml" "$PROD_HOST:$PROD_DIR/" \
        "$REPO/docker/Caddyfile.prod" "$PROD_HOST:$PROD_DIR/docker/"

    ssh -o StrictHostKeyChecking=no "$PROD_HOST" \
        "cd $PROD_DIR && ./scripts/deploy.sh $DIGEST" 2>&1 | tail -5

    # Verify
    sleep 10
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 https://skylines.aero/ || echo "000")
    if [ "$HTTP_CODE" = "200" ]; then
        log "Deploy verified — HTTP $HTTP_CODE"
        echo "$LATEST_SHA" > "$STATE_FILE"
    else
        log "WARNING: Verification failed — HTTP $HTTP_CODE"
        exit 1
    fi
}

main "$@"
