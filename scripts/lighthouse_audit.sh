#!/usr/bin/env bash
# Run a Lighthouse audit against a target URL (defaults to local Flask server).
set -euo pipefail

TARGET_URL="${1:-http://127.0.0.1:5006/}"
OUT_PATH="${2:-/tmp/tutortrack-lighthouse.json}"
STARTED_LOCAL=0

if [ -z "${CHROME_PATH:-}" ]; then
  PW_CHROME="$(find "$HOME/Library/Caches/ms-playwright" "$HOME/.cache/ms-playwright" -name "Google Chrome for Testing" -o -name "chrome" 2>/dev/null | head -n 1 || true)"
  if [ -n "$PW_CHROME" ]; then
    export CHROME_PATH="$PW_CHROME"
  fi
fi

if [[ "$TARGET_URL" == http://127.0.0.1:5006* ]] && ! curl -sf http://127.0.0.1:5006/healthz >/dev/null 2>&1; then
  PY_BIN="./venv/bin/python"
  [ -x "$PY_BIN" ] || PY_BIN="python3"
  APP_ENV=testing FLASK_SECRET_KEY=lighthouse-audit PORT=5006 "$PY_BIN" wsgi.py >/tmp/tt_lh_server.log 2>&1 &
  SRV_PID=$!
  STARTED_LOCAL=1
  trap 'kill "$SRV_PID" 2>/dev/null || true' EXIT
  for _ in $(seq 1 30); do
    if curl -sf http://127.0.0.1:5006/healthz >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

npx --yes lighthouse "$TARGET_URL" \
  --output=json --output-path="$OUT_PATH" \
  --chrome-flags="--headless=new --no-sandbox --disable-gpu" \
  --only-categories=performance,accessibility,best-practices,seo \
  --no-enable-error-reporting \
  --quiet

python3 - "$OUT_PATH" "$TARGET_URL" <<'PYEOF'
import json, sys
out_path, url = sys.argv[1], sys.argv[2]
data = json.load(open(out_path))
print(f"Lighthouse scores for {url}:")
for cat_id, cat in data["categories"].items():
    print(f"  {cat_id}: {int((cat['score'] or 0) * 100)}")
PYEOF
