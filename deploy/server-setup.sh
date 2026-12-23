#!/usr/bin/env bash
# One-time setup script for Hetzner VPS.
# Run as root from the project directory:
#   bash deploy/server-setup.sh
#
# After this runs, push to main will auto-deploy via GitHub Actions.
set -euo pipefail

DOMAIN="thetutortrack.com"
EMAIL="anandonit.92@gmail.com"
APP_DIR="/opt/tutortrack"
PREVIEWS_DIR="/opt/previews"
REPO_URL="https://github.com/asur08/TutorTrack-AI.git"  # update if different

log() { echo -e "\n\033[1;32m[SETUP]\033[0m $*"; }
warn() { echo -e "\033[1;33m[WARN]\033[0m $*"; }

# ── Detect where the app currently lives ─────────────────────────────────
CURRENT_DIR=$(find /root /home /var /opt -name "wsgi.py" -not -path "*/venv/*" 2>/dev/null | head -1 | xargs dirname || echo "")

log "System packages..."
apt-get update -qq
apt-get install -y -qq nginx python3 python3-pip python3-venv git curl ufw certbot python3-certbot-nginx rsync postgresql-client sqlite3

# ── App directory ─────────────────────────────────────────────────────────
log "Setting up app directory at $APP_DIR..."
mkdir -p "$APP_DIR" "$PREVIEWS_DIR"

if [ -d "$APP_DIR/.git" ]; then
    log "App already at $APP_DIR — updating."
    cd "$APP_DIR"
    git pull origin main
elif [ -n "$CURRENT_DIR" ] && [ "$CURRENT_DIR" != "$APP_DIR" ]; then
    warn "App found at $CURRENT_DIR — moving to $APP_DIR."
    warn "Review and press Enter to continue (Ctrl+C to abort)."
    read -r
    cp -a "$CURRENT_DIR/." "$APP_DIR/"
    cd "$APP_DIR"
    git remote set-url origin "$REPO_URL" 2>/dev/null || true
else
    log "Cloning from GitHub..."
    git clone "$REPO_URL" "$APP_DIR"
    cd "$APP_DIR"
fi

# ── Python venv ───────────────────────────────────────────────────────────
log "Python venv and dependencies..."
cd "$APP_DIR"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt --quiet

# ── Make scripts executable ───────────────────────────────────────────────
chmod +x deploy/deploy.sh deploy/preview-create.sh deploy/preview-destroy.sh

# ── systemd service ───────────────────────────────────────────────────────
log "Installing systemd service..."
cp deploy/tutortrack.service /etc/systemd/system/tutortrack.service
systemctl daemon-reload
systemctl enable tutortrack

# ── SSH key for GitHub Actions ────────────────────────────────────────────
log "Generating deploy SSH key..."
KEY_FILE="/root/.ssh/github_actions_deploy"
if [ ! -f "$KEY_FILE" ]; then
    ssh-keygen -t ed25519 -C "github-actions-deploy" -f "$KEY_FILE" -N ""
    cat "$KEY_FILE.pub" >> /root/.ssh/authorized_keys
    chmod 600 /root/.ssh/authorized_keys
fi

echo ""
echo "════════════════════════════════════════════════════════════"
echo "  Add this as GitHub secret HETZNER_SSH_KEY:"
echo "════════════════════════════════════════════════════════════"
cat "$KEY_FILE"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "  Add this as GitHub secret HETZNER_HOST:"
hostname -I | awk '{print $1}'
echo "════════════════════════════════════════════════════════════"
echo ""

# ── Firewall ──────────────────────────────────────────────────────────────
log "Firewall..."
ufw allow 22/tcp comment "SSH"
ufw allow 80/tcp comment "HTTP"
ufw allow 443/tcp comment "HTTPS"
ufw --force enable

# ── nginx ─────────────────────────────────────────────────────────────────
log "nginx config..."
cp deploy/nginx-main.conf /etc/nginx/sites-available/tutortrack.conf
ln -sf /etc/nginx/sites-available/tutortrack.conf /etc/nginx/sites-enabled/tutortrack.conf
rm -f /etc/nginx/sites-enabled/default
nginx -t

# ── SSL cert ──────────────────────────────────────────────────────────────
log "SSL certificate for $DOMAIN..."
certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN" \
    --non-interactive --agree-tos -m "$EMAIL" --redirect

# ── Start app ─────────────────────────────────────────────────────────────
log "Starting TutorTrack..."
systemctl start tutortrack
sleep 5
systemctl reload nginx

# Health check
if curl -sf "https://$DOMAIN/healthz" >/dev/null 2>&1; then
    log "App is live at https://$DOMAIN"
else
    warn "Health check failed. Check: journalctl -u tutortrack -n 50"
fi

log "=== Server setup complete ==="
echo ""
echo "Next steps:"
echo "  1. Copy HETZNER_SSH_KEY printed above → GitHub repo Settings → Secrets"
echo "  2. Copy HETZNER_HOST printed above    → GitHub repo Settings → Secrets"
echo "  3. Add N8N_DEPLOY_WEBHOOK_URL         → GitHub repo Settings → Secrets"
echo "  4. For branch previews, add *.preview.$DOMAIN DNS wildcard → this server IP"
echo "  5. Push to main and watch it deploy automatically."
