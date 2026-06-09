#!/usr/bin/env bash
# Runs on the Hetzner server on every push to main.
# Called by GitHub Actions via SSH.
set -euo pipefail

APP_DIR="/opt/tutortrack"
APP_SRC_DIR="/opt/tutortrack/app-src"
LOG="/opt/tutortrack/deploy.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

# Sanity check: ensure HETZNER=1 is in .env so the app runs in production mode
# (enables HTTPS-only cookies, HSTS, strict security headers).
if [ -f "$APP_DIR/.env" ]; then
  if ! grep -q "^HETZNER=1" "$APP_DIR/.env"; then
    log "WARNING: HETZNER=1 not found in $APP_DIR/.env — adding it now."
    echo "HETZNER=1" >> "$APP_DIR/.env"
  fi
else
  log "WARNING: $APP_DIR/.env not found. Creating minimal .env with HETZNER=1."
  echo "HETZNER=1" > "$APP_DIR/.env"
fi

log "=== Deploy started — $(git -C "$APP_SRC_DIR" rev-parse --short HEAD 2>/dev/null || echo 'unknown') ==="

if git -C "$APP_SRC_DIR" rev-parse --is-inside-work-tree &>/dev/null; then
  cd "$APP_SRC_DIR"
  log "Fetching latest code and resetting local changes in source directory..."
  git fetch origin
  git reset --hard origin/main
else
  log "Source directory is not a valid git repository (synced directly). Cleaning up any stale .git and skipping git commands."
  rm -rf "$APP_SRC_DIR/.git"
fi

log "Syncing files to active application directory..."
# Sync files while protecting active session database, venv, .env, and logs.
# Exclude .git/ from running folder and ignore exit status 24 (vanished files warning).
rsync -a --delete \
  --exclude 'app-src/' \
  --exclude '.git/' \
  --exclude 'venv/' \
  --exclude '.env' \
  --exclude 'instance/' \
  --exclude '*.db' \
  --exclude '*.log' \
  "$APP_SRC_DIR/" "$APP_DIR/" || [ $? -eq 24 ]

cd "$APP_DIR"

log "Activating virtualenv and upgrading dependencies..."
if [ ! -d "venv" ] || [ ! -f "venv/bin/activate" ]; then
  log "Virtualenv not found or broken in $APP_DIR. Recreating virtualenv..."
  python3 -m venv venv
fi
source venv/bin/activate
pip install -r requirements.txt --quiet

log "Running migrations..."
# If alembic_version table doesn't exist, the DB was created via
# db.create_all() and all tables already exist. Stamp at head so
# Alembic treats all migrations as already applied.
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
"
flask db upgrade

log "Installing/updating tutortrack systemd service..."
cp "$APP_DIR/deploy/tutortrack.service" /etc/systemd/system/tutortrack.service
systemctl daemon-reload
systemctl enable tutortrack

log "Restarting tutortrack systemd service..."
systemctl restart tutortrack

log "Health check..."
# Read port from .env if present, fallback to 8000
PORT=8000
if [ -f ".env" ]; then
  PORT=$(grep -E "^PORT=" .env | cut -d= -f2 | tr -d '"'\'' ' || echo "8000")
  if [ -z "$PORT" ]; then
    PORT=8000
  fi
fi

log "Health checking on http://localhost:$PORT/healthz..."
for i in $(seq 1 15); do
    if curl -sf "http://localhost:$PORT/healthz" >/dev/null 2>&1; then
        log "Health check passed (attempt $i)."
        log "=== Deploy complete ==="
        exit 0
    fi
    sleep 2
done

log "ERROR: Health check failed after 30s."
log "=== Systemd Service Logs ==="
journalctl -u tutortrack -n 50 --no-pager
exit 1


