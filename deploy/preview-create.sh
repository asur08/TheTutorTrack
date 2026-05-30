#!/usr/bin/env bash
# Creates a preview environment for a PR branch.
# Usage: preview-create.sh <branch-name>
# Called by GitHub Actions via SSH.
set -euo pipefail

BRANCH="${1:?Usage: preview-create.sh <branch-name>}"

# Sanitise branch name for use in URLs and paths (max 40 chars).
SAFE=$(echo "$BRANCH" \
    | tr '[:upper:]' '[:lower:]' \
    | tr '/' '-' \
    | tr '_' '-' \
    | sed 's/[^a-z0-9-]//g' \
    | cut -c1-40 \
    | sed 's/-*$//')

PREVIEW_DIR="/opt/previews/$SAFE"
PORT_MIN=8100
PORT_MAX=8199
REPO_URL=$(git -C /opt/tutortrack remote get-url origin)

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

# Pick first port in range not already bound or claimed by another preview.
find_free_port() {
    for port in $(seq $PORT_MIN $PORT_MAX); do
        # Skip if port bound by any process.
        ss -tlnp 2>/dev/null | grep -q ":$port " && continue
        # Skip if another preview already registered this port.
        grep -qr "^$port$" /opt/previews/*/.port 2>/dev/null && continue
        echo "$port"
        return 0
    done
    echo "ERROR: No free ports in range $PORT_MIN-$PORT_MAX" >&2
    exit 1
}

log "Creating preview for branch '$BRANCH' (safe: '$SAFE')..."

# ── Checkout ───────────────────────────────────────────────────────────────
if [ -d "$PREVIEW_DIR/.git" ]; then
    log "Updating existing checkout..."
    cd "$PREVIEW_DIR"
    git fetch origin
    git checkout "$BRANCH" 2>/dev/null || git checkout -b "$BRANCH" "origin/$BRANCH"
    git reset --hard "origin/$BRANCH"
else
    log "Cloning branch '$BRANCH'..."
    git clone --branch "$BRANCH" --depth 1 "$REPO_URL" "$PREVIEW_DIR"
    cd "$PREVIEW_DIR"
fi

# ── Python env ────────────────────────────────────────────────────────────
log "Setting up virtualenv..."
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt --quiet

# ── Port assignment ───────────────────────────────────────────────────────
PORT=$(find_free_port)
echo "$PORT" > "$PREVIEW_DIR/.port"
log "Assigned port $PORT."

# ── Environment ───────────────────────────────────────────────────────────
# Start from main .env (shares DB, API keys, etc.) and override preview vars.
cp /opt/tutortrack/.env "$PREVIEW_DIR/.env"
cat >> "$PREVIEW_DIR/.env" <<ENVEOF
PORT=$PORT
IS_PREVIEW=true
PREVIEW_BRANCH=$SAFE
ENVEOF

# ── Migrations ────────────────────────────────────────────────────────────
FLASK_APP=wsgi.py flask db upgrade

# ── Start Gunicorn ────────────────────────────────────────────────────────
log "Starting gunicorn on port $PORT..."
set -a; source "$PREVIEW_DIR/.env"; set +a

nohup venv/bin/gunicorn \
    --bind "0.0.0.0:$PORT" \
    --workers 1 \
    --threads 2 \
    --timeout 60 \
    --pid "$PREVIEW_DIR/gunicorn.pid" \
    --access-logfile "$PREVIEW_DIR/access.log" \
    --error-logfile "$PREVIEW_DIR/error.log" \
    wsgi:app >> "$PREVIEW_DIR/access.log" 2>&1 &

# Wait for gunicorn to write PID and start listening.
for i in $(seq 1 15); do
    [ -f "$PREVIEW_DIR/gunicorn.pid" ] && \
    curl -sf "http://localhost:$PORT/healthz" >/dev/null 2>&1 && break
    sleep 2
done

# ── nginx vhost ───────────────────────────────────────────────────────────
VHOST="/etc/nginx/sites-available/preview-${SAFE}.conf"
cat > "$VHOST" <<NGINXEOF
server {
    listen 80;
    server_name ${SAFE}.preview.thetutortrack.com;

    location / {
        proxy_pass         http://127.0.0.1:${PORT};
        proxy_set_header   Host              \$host;
        proxy_set_header   X-Real-IP         \$remote_addr;
        proxy_set_header   X-Forwarded-For   \$proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto \$scheme;
        proxy_read_timeout 60s;
    }
}
NGINXEOF

ln -sf "$VHOST" "/etc/nginx/sites-enabled/preview-${SAFE}.conf"
nginx -t && systemctl reload nginx

PREVIEW_URL="http://${SAFE}.preview.thetutortrack.com"
log "Preview live: $PREVIEW_URL"
echo "$PREVIEW_URL"
