#!/usr/bin/env bash
# Runs on the AWS Lightsail server on every push to main.
# Called by GitHub Actions via SSH or executed manually.
set -euo pipefail

APP_DIR="/var/www/html"
APP_SRC_DIR="/var/www/html/app-src"
LOG="/var/www/html/deploy.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

log "=== Deploy started — $(git -C "$APP_DIR" rev-parse --short HEAD 2>/dev/null || echo 'unknown') ==="

if [ -d "$APP_SRC_DIR" ]; then
  log "Syncing files from staging ($APP_SRC_DIR) to active application directory ($APP_DIR)..."
  rsync -a --delete \
    --exclude 'app-src/' \
    --exclude '.git/' \
    --exclude '.next/' \
    --exclude '.claude/' \
    --exclude 'venv/' \
    --exclude 'node_modules/' \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    --exclude '.env' \
    --exclude 'instance/' \
    --exclude '*.db*' \
    --exclude '*.log' \
    "$APP_SRC_DIR/" "$APP_DIR/" || true
fi

cd "$APP_DIR"

log "Activating virtualenv and upgrading dependencies..."
if [ ! -d "venv" ] || [ ! -f "venv/bin/activate" ]; then
  log "Virtualenv not found or broken in $APP_DIR. Recreating virtualenv..."
  python3 -m venv venv
fi
source venv/bin/activate
pip install -r requirements.txt --quiet

log "Running migrations..."
python -c "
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
" || true
flask db upgrade || true

log "Updating tutortrack systemd service definition..."
if [ -f "$APP_DIR/deploy/tutortrack.service" ]; then
  sudo cp "$APP_DIR/deploy/tutortrack.service" /etc/systemd/system/tutortrack.service
  sudo systemctl daemon-reload
fi

log "Restarting tutortrack systemd service..."
sudo systemctl restart tutortrack

log "Health check..."
PORT=8000
if [ -f ".env" ]; then
  PORT=$(grep -E "^PORT=" .env | cut -d= -f2 | tr -d '"'\'' ' || echo "8000")
  if [ -z "$PORT" ]; then
    PORT=8000
  fi
fi

log "Health checking on http://localhost:$PORT/healthz..."
for i in $(seq 1 30); do
    if curl -sf "http://localhost:$PORT/healthz" >/dev/null 2>&1; then
        log "Health check passed (attempt $i)."
        log "=== Deploy complete ==="
        exit 0
    fi
    sleep 2
done

log "Health check failed after 60 seconds."
exit 1
