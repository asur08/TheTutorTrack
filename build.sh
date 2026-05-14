#!/usr/bin/env bash
# Render build hook. Runs once per deploy on the build instance, not in
# the worker process — this is the right place for migrations.
set -euo pipefail

echo "[build] installing python deps"
pip install --no-cache-dir -r requirements.txt

echo "[build] installing node deps and building css"
npm install
npm run build:css

if [ -d "DesignArena" ]; then
  echo "[build] building DesignArena frontend"
  cd DesignArena && npm install && npm run build && cd ..
fi

echo "[build] running database migrations (alembic)"
FLASK_APP=wsgi.py flask db upgrade

echo "[build] done"
