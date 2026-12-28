#!/usr/bin/env bash
# Pull-based deploy script for SkyLines production VM.
# Pulls a digest-pinned image from GHCR and restarts the stack.
#
# Usage:
#   ./scripts/deploy.sh sha256:0123456789abcdef...  (64 hex chars)
#
# Environment:
#   SKYLINES_DIR  - Path to repo (default: /opt/skylines)
#   COMPOSE_FILE  - Compose files (default: docker-compose.prod.yml if unset in env and .env)
#   DRY_RUN       - Set to 1 to validate without deploying

set -euo pipefail

readonly IMAGE_REGISTRY="ghcr.io/skylines-project/skylines"
readonly DIGEST_PATTERN='^sha256:[0-9a-f]{64}$'
readonly SKYLINES_DIR="${SKYLINES_DIR:-/opt/skylines}"
readonly APP_SERVICES="migrate api worker tracking tracking-cleanup mapserver mapproxy-init mapproxy"

usage() {
    echo "Usage: $0 <digest>"
    echo
    echo "Arguments:"
    echo "  digest  Image digest in format sha256:<64 hex chars>"
    echo
    echo "Examples:"
    echo "  $0 sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    echo
    echo "Environment variables:"
    echo "  SKYLINES_DIR   Path to skylines repository (default: /opt/skylines)"
    echo "  COMPOSE_FILE   Compose files (default: docker-compose.prod.yml if unset in env and .env)"
    echo "  DRY_RUN        Set to 1 to validate without deploying"
    exit 1
}

log() {
    echo "[$(date -u '+%Y-%m-%d %H:%M:%S UTC')] $*"
}

die() {
    echo "Error: $*" >&2
    exit 1
}

validate_digest() {
    local digest="$1"

    # Reject empty input
    [[ -z "$digest" ]] && die "Digest cannot be empty"

    # Reject moving tags (must start with sha256:)
    if [[ "$digest" != sha256:* ]]; then
        die "Digest must start with 'sha256:' - moving tags like ':latest' are not allowed"
    fi

    # Validate full format
    if ! [[ "$digest" =~ $DIGEST_PATTERN ]]; then
        die "Invalid digest format. Expected sha256:<64 hex chars>, got: $digest"
    fi
}

get_current_digest() {
    # Get the RepoDigest of the currently running API container's image.
    # Returns the digest portion (sha256:...) if found, or "unknown" if:
    # - No api container is running
    # - The image was built locally (no RepoDigest)
    # - The image is not from IMAGE_REGISTRY
    local container_id config_image image_id repo_digests matching_digest

    container_id=$(docker compose ps -q api 2>/dev/null | head -1) || true
    if [[ -z "$container_id" ]]; then
        echo "unknown"
        return
    fi

    # First try: check if .Config.Image is a digest reference we can extract from
    config_image=$(docker inspect --format '{{.Config.Image}}' "$container_id" 2>/dev/null) || true
    if [[ "$config_image" == "${IMAGE_REGISTRY}@sha256:"* ]]; then
        echo "${config_image#*@}"
        return
    fi

    # Second try: get the container's image ID, then look up its RepoDigests
    image_id=$(docker inspect --format '{{.Image}}' "$container_id" 2>/dev/null) || true
    if [[ -z "$image_id" ]]; then
        echo "unknown"
        return
    fi

    repo_digests=$(docker image inspect --format '{{range .RepoDigests}}{{.}}{{"\n"}}{{end}}' "$image_id" 2>/dev/null) || true
    matching_digest=$(echo "$repo_digests" | grep -F "${IMAGE_REGISTRY}@sha256:" | head -1) || true
    if [[ -n "$matching_digest" ]]; then
        echo "${matching_digest#*@}"
        return
    fi

    echo "unknown"
}

verify_pulled_image() {
    local image="$1"
    local expected_digest="$2"
    local repo_digests

    # Get all RepoDigests for the pulled image
    repo_digests=$(docker inspect --format '{{range .RepoDigests}}{{.}}{{"\n"}}{{end}}' "$image" 2>/dev/null) || true

    # Check if our expected registry@digest is in the list
    if echo "$repo_digests" | grep -Fxq "${IMAGE_REGISTRY}@${expected_digest}"; then
        return 0
    fi

    die "Pulled image digest mismatch: expected ${IMAGE_REGISTRY}@${expected_digest} not found in RepoDigests"
}

update_env_file() {
    # Atomically update SKYLINES_IMAGE in .env
    local image="$1"
    local tmp_file

    tmp_file=$(mktemp "${SKYLINES_DIR}/.env.XXXXXX")
    chmod 600 "$tmp_file"

    if [[ -f .env ]]; then
        # Replace existing SKYLINES_IMAGE line or copy file as-is
        if grep -qE '^[[:space:]]*SKYLINES_IMAGE=' .env; then
            sed 's|^[[:space:]]*SKYLINES_IMAGE=.*|SKYLINES_IMAGE='"$image"'|' .env > "$tmp_file"
        else
            cp .env "$tmp_file"
            echo "SKYLINES_IMAGE=$image" >> "$tmp_file"
        fi
    else
        echo "SKYLINES_IMAGE=$image" > "$tmp_file"
    fi

    mv "$tmp_file" .env
    log "Updated .env with SKYLINES_IMAGE=$image"
}

main() {
    local digest="${1:-}"

    # Validate arguments
    [[ $# -lt 1 ]] && usage
    [[ "$digest" == "-h" || "$digest" == "--help" ]] && usage

    validate_digest "$digest"

    local image="${IMAGE_REGISTRY}@${digest}"
    log "Target image: $image"

    # Change to skylines directory
    cd "$SKYLINES_DIR" || die "Cannot access $SKYLINES_DIR"

    # Set COMPOSE_FILE default only if unset in both environment and .env
    if [[ -z "${COMPOSE_FILE:-}" ]] && ! grep -qE '^[[:space:]]*COMPOSE_FILE=' .env 2>/dev/null; then
        export COMPOSE_FILE="docker-compose.prod.yml"
        log "Using default COMPOSE_FILE=$COMPOSE_FILE"
    fi

    # Capture current state for rollback info
    local previous_digest
    previous_digest=$(get_current_digest)
    log "Previous digest: $previous_digest"

    # Export for docker-compose
    export SKYLINES_IMAGE="$image"

    # Validate compose configuration
    log "Validating compose configuration..."
    if ! docker compose config --quiet; then
        die "Compose configuration validation failed"
    fi

    # Dry run mode
    if [[ "${DRY_RUN:-0}" == "1" ]]; then
        log "DRY_RUN: Would pull $image and restart stack"
        log "DRY_RUN: Rollback digest would be: $previous_digest"
        exit 0
    fi

    # Pull image
    log "Pulling image..."
    if ! docker pull "$image"; then
        die "Failed to pull image: $image"
    fi

    # Verify image was pulled correctly by checking its RepoDigests
    verify_pulled_image "$image" "$digest"
    log "Image verified: $digest"

    # Persist SKYLINES_IMAGE to .env atomically
    update_env_file "$image"

    # Roll out app services (db and redis config changes need a maintenance window)
    log "Rolling out app services..."
    # shellcheck disable=SC2086
    docker compose up -d --no-deps --remove-orphans $APP_SERVICES </dev/null

    # Wait for API health check
    log "Waiting for API health check..."
    local max_wait=120
    local waited=0
    while [[ $waited -lt $max_wait ]]; do
        if docker compose ps api 2>/dev/null | grep -q "(healthy)"; then
            log "API container healthy"
            break
        fi
        sleep 5
        waited=$((waited + 5))
    done

    if [[ $waited -ge $max_wait ]]; then
        log "API health check timed out after ${max_wait}s"
        log "Check status: docker compose ps"
        if [[ "$previous_digest" != "unknown" ]]; then
            log "Rollback command: $0 $previous_digest"
        fi
        die "Deploy failed: API did not become healthy"
    fi

    # Restart caddy to pick up any Caddyfile changes (single-file bind mount keeps old inode)
    log "Restarting caddy..."
    docker compose restart caddy

    log "Deploy complete"
    log "Rollback command: $0 $previous_digest"
}

main "$@"
