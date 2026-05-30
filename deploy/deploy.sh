#!/usr/bin/env bash
# Runs on the Hetzner server on every push to main.
# Called by GitHub Actions via SSH.
set -euo pipefail

APP_DIR="/opt/tutortrack"
APP_SRC_DIR="/opt/tutortrack/app-src"
LOG="/opt/tutortrack/deploy.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

log "=== Deploy started — $(git -C "$APP_SRC_DIR" rev-parse --short HEAD 2>/dev/null || echo 'unknown') ==="

cd "$APP_SRC_DIR"

log "Fetching latest code and resetting local changes..."
git fetch origin
git reset --hard origin/main

cd "$APP_DIR"

log "Rebuilding and restarting docker containers..."
docker compose up -d --build web_app

log "Running migrations inside the container..."
# If alembic_version table doesn't exist, the DB was created via
# db.create_all() and all tables already exist. Stamp at head so
# Alembic treats all migrations as already applied.
docker compose exec -T web_app python -c "
from app import create_app, db
app = create_app()
with app.app_context():
    try:
        db.session.execute(db.text('SELECT 1 FROM alembic_version LIMIT 1'))
        print('alembic_version exists, running upgrade...')
    except Exception:
        db.session.rollback()
        print('alembic_version missing — stamping at head...')
        import subprocess
        subprocess.run(['flask', 'db', 'stamp', 'head'], check=True)
"
docker compose exec -T web_app flask db upgrade

log "Health check..."
for i in $(seq 1 15); do
    if curl -sf http://localhost:8080/healthz >/dev/null 2>&1; then
        log "Health check passed (attempt $i)."
        log "=== Deploy complete ==="
        exit 0
    fi
    sleep 2
done

log "ERROR: Health check failed after 30s."
exit 1
