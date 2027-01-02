#!/usr/bin/env bash
# Backs up The Tutor Track's database and uploaded files on the server.
#
#   bash /var/www/html/deploy/db-backup.sh nightly      # run by the systemd timer
#   bash /var/www/html/deploy/db-backup.sh pre-deploy   # run by deploy.sh before migrations
#
# What it does (improvement plan B2 and B3):
#   * Postgres: a compressed pg_dump (custom format), then checks the file can
#     be read back (pg_restore --list), so a broken backup is noticed at once.
#   * SQLite: a safe online copy made and read back with Python.
#   * nightly only: a tar.gz of instance/uploads (Study Lab files, logos).
#   * Keeps the newest KEEP_NIGHTLY nightly sets and KEEP_PREDEPLOY pre-deploy
#     copies in BACKUP_DIR and deletes older ones.
#   * Optional off-server copy: if BACKUP_S3_URI is set in .env (for example
#     s3://my-bucket/tutortrack) and the aws command is installed, each file is
#     copied there too. Storage there may cost a small monthly fee.
#   * Optional alert: if BACKUP_ALERT_URL is set (for example an n8n webhook),
#     a failure is posted there as JSON.
#
# Never prints the database password.
set -euo pipefail

MODE="${1:-nightly}"
APP_DIR="${APP_DIR:-/var/www/html}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/tutortrack-backups}"
KEEP_NIGHTLY="${KEEP_NIGHTLY:-7}"
KEEP_PREDEPLOY="${KEEP_PREDEPLOY:-5}"
LOG="${BACKUP_LOG:-$APP_DIR/backup.log}"
STAMP="$(date -u '+%Y%m%dT%H%M%SZ')"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] backup($MODE): $*" | tee -a "$LOG" >&2; }

# Read settings from .env without running it as a script.
env_value() {
  local key="$1"
  [ -f "$APP_DIR/.env" ] || return 0
  { grep -E "^${key}=" "$APP_DIR/.env" || true; } | tail -n1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'
}

DATABASE_URL="${DATABASE_URL:-$(env_value DATABASE_URL)}"
BACKUP_S3_URI="${BACKUP_S3_URI:-$(env_value BACKUP_S3_URI)}"
BACKUP_ALERT_URL="${BACKUP_ALERT_URL:-$(env_value BACKUP_ALERT_URL)}"

alert() {
  local message="$1"
  log "FAILED: $message"
  if [ -n "$BACKUP_ALERT_URL" ] && command -v curl >/dev/null 2>&1; then
    curl -s -m 10 -X POST -H 'Content-Type: application/json' \
      --data "{\"event\":\"backup_failed\",\"mode\":\"$MODE\",\"message\":\"${message//\"/\'}\",\"host\":\"$(hostname)\"}" \
      "$BACKUP_ALERT_URL" >/dev/null || true
  fi
}

on_error() { alert "step failed at line $1"; exit 1; }
trap 'on_error $LINENO' ERR

mkdir -p "$BACKUP_DIR/$MODE"
chmod 700 "$BACKUP_DIR"
umask 077

copy_off_server() {
  local file="$1"
  if [ -n "$BACKUP_S3_URI" ]; then
    if command -v aws >/dev/null 2>&1; then
      aws s3 cp --only-show-errors "$file" "${BACKUP_S3_URI%/}/$MODE/$(basename "$file")"
      log "Copied $(basename "$file") off the server."
    else
      log "WARNING: BACKUP_S3_URI is set but the aws command is not installed; kept on this server only."
    fi
  fi
}

DB_FILE=""
case "$DATABASE_URL" in
  postgres://*|postgresql://*|postgresql+*://*)
    if ! command -v pg_dump >/dev/null 2>&1; then
      alert "pg_dump is not installed (sudo apt-get install postgresql-client)"
      exit 1
    fi
    # pg_dump does not understand the "+psycopg2" part of SQLAlchemy URLs.
    PG_URL="$(echo "$DATABASE_URL" | sed -E 's#^postgresql\+[a-z0-9]+://#postgresql://#; s#^postgres://#postgresql://#')"
    DB_FILE="$BACKUP_DIR/$MODE/db-$STAMP.dump"
    pg_dump --format=custom --no-owner --no-privileges --dbname="$PG_URL" --file="$DB_FILE"
    pg_restore --list "$DB_FILE" >/dev/null
    ;;
  sqlite:///*|"")
    path="${DATABASE_URL#sqlite:///}"
    [ -z "$DATABASE_URL" ] && path="tutortrack.db"
    case "$path" in /*) ;; *) path="$APP_DIR/$path" ;; esac
    if [ ! -f "$path" ] && [ -f "$APP_DIR/instance/$(basename "$path")" ]; then
      path="$APP_DIR/instance/$(basename "$path")"
    fi
    if [ ! -f "$path" ]; then
      alert "SQLite database file not found"
      exit 1
    fi
    DB_FILE="$BACKUP_DIR/$MODE/db-$STAMP.sqlite3"
    # Python's own backup call, so nothing extra has to be installed. A plain
    # copy misses whatever is still in the -wal file, which can be everything.
    # It also reads the copy back, and fails if it is damaged or has no tables.
    python3 - "$path" "$DB_FILE" <<'PY'
import sqlite3
import sys
source, copy = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
source.backup(copy)
if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
    sys.exit("the copy is damaged")
if not copy.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]:
    sys.exit("the copy is empty")
copy.close()
PY
    gzip -f "$DB_FILE"
    DB_FILE="$DB_FILE.gz"
    ;;
  *)
    alert "unknown database type in DATABASE_URL"
    exit 1
    ;;
esac
log "Database saved to $DB_FILE ($(du -h "$DB_FILE" | cut -f1))."
copy_off_server "$DB_FILE"

if [ "$MODE" = "nightly" ] && [ -d "$APP_DIR/instance/uploads" ]; then
  UPLOADS_FILE="$BACKUP_DIR/$MODE/uploads-$STAMP.tar.gz"
  tar -czf "$UPLOADS_FILE" -C "$APP_DIR/instance" uploads
  log "Uploads saved to $UPLOADS_FILE ($(du -h "$UPLOADS_FILE" | cut -f1))."
  copy_off_server "$UPLOADS_FILE"
fi

# Keep only the newest copies on this server.
keep="$KEEP_NIGHTLY"
[ "$MODE" = "pre-deploy" ] && keep="$KEEP_PREDEPLOY"
for prefix in db uploads; do
  { ls -1t "$BACKUP_DIR/$MODE/$prefix-"* 2>/dev/null || true; } | tail -n +"$((keep + 1))" | xargs -r rm -f --
done

log "Done."
# deploy.sh reads the last line to log where the copy is.
echo "$DB_FILE"
