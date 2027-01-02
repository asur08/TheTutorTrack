#!/usr/bin/env bash
# Runs on the AWS Lightsail server for each tested commit on main.
# Called by the "Production Deployment" GitHub workflow over SSH, or by hand:
#
#   bash /var/www/html/app-src/deploy/deploy.sh <commit-sha>
#
# What it does:
#   1. Saves a copy of the code that is live now (.previous-release/).
#   2. Copies the new code from the staging folder (app-src/) into place,
#      installs packages, runs migrations and restarts the service.
#   3. Checks /healthz. If the new version does not come up healthy, or any
#      step above fails, it puts the saved copy back, restarts, and exits 1
#      so the workflow shows the deploy as failed.
#   4. On success it records the commit in .deployed-sha, which the workflow
#      reads to avoid deploying the same or an older commit twice.
#
# Database safety (improvement plan B3):
#   * When there are database updates (migrations) to run, a copy of the
#     database is saved first (deploy/db-backup.sh pre-deploy).
#   * A failed migration now stops the deploy and puts the previous code back.
#     It used to log a warning and go live anyway, so pages broke.
#   * If the migrations table can't be read, the deploy stops. It used to
#     mark every migration as done without running any of them.
# A rollback restores code only. To undo a migration, restore the saved copy
# by hand (see docs/BACKUPS.md).
set -euo pipefail

NEW_SHA="${1:-unknown}"
APP_DIR="/var/www/html"
APP_SRC_DIR="/var/www/html/app-src"
PREV_DIR="$APP_DIR/.previous-release"
SHA_FILE="$APP_DIR/.deployed-sha"
LOG="/var/www/html/deploy.log"

# Files that live only on the server and must never be copied or deleted.
EXCLUDES=(
  --exclude 'app-src/'
  --exclude '.previous-release/'
  --exclude '.deployed-sha'
  --exclude '.git/'
  --exclude '.next/'
  --exclude '.claude/'
  --exclude 'venv/'
  --exclude 'node_modules/'
  --exclude '__pycache__/'
  --exclude '*.pyc'
  --exclude '.env'
  --exclude 'instance/'
  --exclude '*.db*'
  --exclude '*.log'
)

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

PREV_SHA="$(cat "$SHA_FILE" 2>/dev/null || true)"
log "=== Deploy started — new ${NEW_SHA:0:7}, live ${PREV_SHA:0:7} ==="

health_check() {
  local port=8000
  if [ -f "$APP_DIR/.env" ]; then
    port=$(grep -E "^PORT=" "$APP_DIR/.env" | cut -d= -f2 | tr -d '"'\'' ' || true)
    [ -z "$port" ] && port=8000
  fi
  log "Health checking on http://localhost:$port/healthz..."
  for i in $(seq 1 30); do
    if curl -sf "http://localhost:$port/healthz" >/dev/null 2>&1; then
      log "Health check passed (attempt $i)."
      return 0
    fi
    sleep 2
  done
  log "Health check failed after 60 seconds."
  return 1
}

rollback() {
  trap - ERR
  set +e
  if [ ! -d "$PREV_DIR" ]; then
    log "!!! No saved copy to roll back to. Leaving the new version in place."
    exit 1
  fi
  log "!!! Deploy of ${NEW_SHA:0:7} failed — restoring the previous version (${PREV_SHA:0:7})..."
  rsync -a --delete "${EXCLUDES[@]}" "$PREV_DIR/" "$APP_DIR/"
  cd "$APP_DIR"
  # shellcheck disable=SC1091
  source venv/bin/activate
  pip install -r requirements.txt --quiet
  if [ -f "$APP_DIR/deploy/tutortrack.service" ]; then
    sudo cp "$APP_DIR/deploy/tutortrack.service" /etc/systemd/system/tutortrack.service
    sudo systemctl daemon-reload
  fi
  sudo systemctl restart tutortrack
  if health_check; then
    log "=== Rolled back to ${PREV_SHA:0:7}; the site is running the previous version ==="
  else
    log "!!! Rollback did not come up healthy either. Manual attention needed."
  fi
  exit 1
}

# ── 1. Save the live version so we can go back to it ────────────────────────
if [ -f "$APP_DIR/wsgi.py" ]; then
  log "Saving a copy of the live version to $PREV_DIR..."
  mkdir -p "$PREV_DIR"
  rsync -a --delete "${EXCLUDES[@]}" "$APP_DIR/" "$PREV_DIR/"
fi

# From here on, any failed step puts the saved copy back.
trap rollback ERR

# ── 2. Put the new version in place ─────────────────────────────────────────
if [ -d "$APP_SRC_DIR" ]; then
  log "Syncing files from staging ($APP_SRC_DIR) to active application directory ($APP_DIR)..."
  rc=0
  rsync -a --delete "${EXCLUDES[@]}" "$APP_SRC_DIR/" "$APP_DIR/" || rc=$?
  # 24 = some files vanished while copying, which is harmless.
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 24 ]; then
    log "rsync failed (exit $rc)."
    rollback
  fi
fi

cd "$APP_DIR"

log "Activating virtualenv and upgrading dependencies..."
if [ ! -d "venv" ] || [ ! -f "venv/bin/activate" ]; then
  log "Virtualenv not found or broken in $APP_DIR. Recreating virtualenv..."
  python3 -m venv venv
fi
# shellcheck disable=SC1091
source venv/bin/activate
pip install -r requirements.txt --quiet

log "Checking database updates (migrations)..."
# Which kind of database the migration step talks to (never the password).
DB_KIND="$(python -c "
from app import create_app, db
app = create_app()
with app.app_context():
    url = db.engine.url
    print(url.get_backend_name(), 'on', url.host or 'a local file')
" 2>/dev/null | tail -n1 || echo unknown)"
log "Migrations will run against: $DB_KIND"

if ! python -c "
from app import create_app, db
app = create_app()
with app.app_context():
    db.session.execute(db.text('SELECT 1 FROM alembic_version LIMIT 1'))
"; then
  log "!!! The migrations table (alembic_version) could not be read. Stopping instead of guessing."
  rollback
fi

# Keep only lines that look like "<revision>" or "<revision> (head)", so other
# start-up messages don't get mixed in.
rev_ids() { grep -E '^[0-9A-Za-z_]+( \(head\))?( \(mergepoint\))?$' | awk '{print $1}' | sort | xargs; }
CURRENT_REV="$(flask db current 2>/dev/null | rev_ids || true)"
HEAD_REV="$(flask db heads 2>/dev/null | rev_ids || true)"
if [ -n "$HEAD_REV" ] && [ "$CURRENT_REV" = "$HEAD_REV" ]; then
  log "Database is up to date ($CURRENT_REV); no migrations to run."
else
  log "Database at '${CURRENT_REV:-none}', code expects '${HEAD_REV:-unknown}'. Saving a copy first..."
  if BACKUP_PATH="$(APP_DIR="$APP_DIR" bash "$APP_DIR/deploy/db-backup.sh" pre-deploy | tail -n1)"; then
    log "Pre-migration copy saved: $BACKUP_PATH"
  else
    log "WARNING: could not save a pre-migration copy (see backup.log). Continuing with the migration."
  fi
  log "Running migrations..."
  if ! flask db upgrade; then
    log "!!! 'flask db upgrade' failed. Stopping and putting the previous version back."
    rollback
  fi
fi

log "Updating tutortrack systemd service definition..."
if [ -f "$APP_DIR/deploy/tutortrack.service" ]; then
  sudo cp "$APP_DIR/deploy/tutortrack.service" /etc/systemd/system/tutortrack.service
  sudo systemctl daemon-reload
fi

# Nightly backup timer (plan B2). Not fatal: the site still deploys if this
# step can't run, and the log says so.
if [ -f "$APP_DIR/deploy/tutortrack-backup.timer" ]; then
  if sudo cp "$APP_DIR/deploy/tutortrack-backup.service" /etc/systemd/system/tutortrack-backup.service \
    && sudo cp "$APP_DIR/deploy/tutortrack-backup.timer" /etc/systemd/system/tutortrack-backup.timer \
    && sudo systemctl daemon-reload \
    && sudo systemctl enable --now tutortrack-backup.timer >/dev/null 2>&1; then
    log "Nightly backup timer is on."
  else
    log "WARNING: could not switch on the nightly backup timer."
  fi
fi

# Retry timer for saved background jobs (plan B4). Not fatal either.
if [ -f "$APP_DIR/deploy/tutortrack-jobs.timer" ]; then
  if sudo cp "$APP_DIR/deploy/tutortrack-jobs.service" /etc/systemd/system/tutortrack-jobs.service \
    && sudo cp "$APP_DIR/deploy/tutortrack-jobs.timer" /etc/systemd/system/tutortrack-jobs.timer \
    && sudo systemctl daemon-reload \
    && sudo systemctl enable --now tutortrack-jobs.timer >/dev/null 2>&1; then
    log "Background job retry timer is on."
  else
    log "WARNING: could not switch on the background job retry timer."
  fi
fi

log "Restarting tutortrack systemd service..."
sudo systemctl restart tutortrack

# ── 3. Check the new version, or go back ────────────────────────────────────
if ! health_check; then
  rollback
fi

trap - ERR
echo "$NEW_SHA" > "$SHA_FILE"
log "=== Deploy complete — ${NEW_SHA:0:7} is live ==="
