#!/usr/bin/env bash
# Destroys a preview environment when a PR is closed.
# Usage: preview-destroy.sh <branch-name>
# Called by GitHub Actions via SSH.
set -euo pipefail

BRANCH="${1:?Usage: preview-destroy.sh <branch-name>}"

SAFE=$(echo "$BRANCH" \
    | tr '[:upper:]' '[:lower:]' \
    | tr '/' '-' \
    | tr '_' '-' \
    | sed 's/[^a-z0-9-]//g' \
    | cut -c1-40 \
    | sed 's/-*$//')

PREVIEW_DIR="/opt/previews/$SAFE"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

log "Destroying preview '$SAFE'..."

# ── Stop Gunicorn ────────────────────────────────────────────────────────
if [ -f "$PREVIEW_DIR/gunicorn.pid" ]; then
    PID=$(cat "$PREVIEW_DIR/gunicorn.pid")
    if kill -0 "$PID" 2>/dev/null; then
        kill -TERM "$PID"
        log "Sent SIGTERM to gunicorn PID $PID."
        sleep 3
        kill -0 "$PID" 2>/dev/null && kill -KILL "$PID" || true
    fi
fi

# Fallback: kill whatever is holding the registered port.
if [ -f "$PREVIEW_DIR/.port" ]; then
    PORT=$(cat "$PREVIEW_DIR/.port")
    fuser -k "${PORT}/tcp" 2>/dev/null || true
fi

# ── Remove Nginx vhost ────────────────────────────────────────────────────
rm -f "/etc/nginx/sites-enabled/preview-${SAFE}.conf"
rm -f "/etc/nginx/sites-available/preview-${SAFE}.conf"
/usr/sbin/nginx -t && systemctl reload nginx

# ── Clean up files ────────────────────────────────────────────────────────
rm -rf "$PREVIEW_DIR"

log "Preview '$SAFE' destroyed."
