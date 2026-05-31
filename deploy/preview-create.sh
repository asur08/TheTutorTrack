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
REPO_URL=$(git -C /opt/tutortrack/app-src remote get-url origin)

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
# Pick first python with venv module available. python3.14 on Debian needs
# python3.14-venv package which may not be installed; older minors usually work.
PYTHON_BIN=""
# Probe BOTH venv and ensurepip — Debian splits ensurepip into separate apt
# package (pythonX.Y-venv). Without it, `python -m venv` fails on ensurepip.
for candidate in python3.12 python3.11 python3.10 python3.13 python3.14 python3; do
    if command -v "$candidate" >/dev/null 2>&1 \
       && "$candidate" -c "import venv, ensurepip" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done
if [ -z "$PYTHON_BIN" ]; then
    # Auto-install venv for the default python3 as last-resort fallback.
    default_ver=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "")
    if [ -n "$default_ver" ]; then
        log "No python with ensurepip found. Attempting: apt install -y python${default_ver}-venv"
        if apt-get install -y "python${default_ver}-venv" >/dev/null 2>&1; then
            if python3 -c "import venv, ensurepip" >/dev/null 2>&1; then
                PYTHON_BIN="python3"
            fi
        fi
    fi
fi
if [ -z "$PYTHON_BIN" ]; then
    log "ERROR: No python3 with venv+ensurepip found. Install manually:"
    log "  apt install python3.14-venv  # or matching minor version"
    exit 1
fi
log "Using $PYTHON_BIN ($($PYTHON_BIN --version))"
"$PYTHON_BIN" -m venv venv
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
# Load env vars from .env file robustly (avoiding direct 'source' which fails on invalid bash syntax)
if [ -f "$PREVIEW_DIR/.env" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
        line=$(echo "$line" | tr -d '\r')
        [[ "$line" =~ ^[[:space:]]*# ]] && continue
        [[ "$line" =~ ^[[:space:]]*$ ]] && continue
        if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)[[:space:]]*=[[:space:]]*(.*)$ ]]; then
            key="${BASH_REMATCH[1]}"
            val="${BASH_REMATCH[2]}"
            if [[ "$val" =~ ^\"(.*)\"$ ]] || [[ "$val" =~ ^\'(.*)\'$ ]]; then
                val="${BASH_REMATCH[1]}"
            fi
            export "$key=$val"
        fi
    done < "$PREVIEW_DIR/.env"
fi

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

# ── Nginx vhost ───────────────────────────────────────────────────────────
VHOST="/etc/nginx/sites-available/preview-${SAFE}.conf"
mkdir -p "/etc/nginx/sites-available"
mkdir -p "/etc/nginx/sites-enabled"
cat > "$VHOST" <<NGINXEOF
server {
    listen 80;
    server_name ${SAFE}.preview.thetutortrack.com;

    location / {
        proxy_pass             http://127.0.0.1:${PORT};
        proxy_set_header       Host              \$host;
        proxy_set_header       X-Real-IP         \$remote_addr;
        proxy_set_header       X-Forwarded-For   \$proxy_add_x_forwarded_for;
        proxy_set_header       X-Forwarded-Proto \$scheme;
        proxy_read_timeout     120s;
        proxy_connect_timeout  10s;
    }
}
NGINXEOF

ln -sf "$VHOST" "/etc/nginx/sites-enabled/preview-${SAFE}.conf"
/usr/sbin/nginx -t
systemctl reload nginx

PREVIEW_URL="http://${SAFE}.preview.thetutortrack.com"
log "Preview live: $PREVIEW_URL"
echo "$PREVIEW_URL"
