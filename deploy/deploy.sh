#!/usr/bin/env bash
# Runs on the Hetzner server on every push to main.
# Called by GitHub Actions via SSH.
set -euo pipefail

APP_DIR="/opt/tutortrack"
LOG="/var/log/tutortrack-deploy.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

log "=== Deploy started — $(git -C "$APP_DIR" rev-parse --short HEAD 2>/dev/null || echo 'unknown') ==="

cd "$APP_DIR"

log "Pulling latest code..."
git pull origin main

log "Installing dependencies..."
source venv/bin/activate
pip install -r requirements.txt --quiet

log "Running migrations..."
FLASK_APP=wsgi.py flask db upgrade

log "Restarting service..."
systemctl restart tutortrack

log "Health check..."
for i in $(seq 1 15); do
    if curl -sf http://localhost:8000/healthz >/dev/null 2>&1; then
        log "Health check passed (attempt $i)."
        log "=== Deploy complete ==="
        exit 0
    fi
    sleep 2
done

log "ERROR: Health check failed after 30s."
exit 1
