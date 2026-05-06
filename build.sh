#!/usr/bin/env bash
# Render build hook. Runs once per deploy on the build instance, not in
# the worker process — this is the right place for migrations.
set -euo pipefail

echo "[build] installing python deps"
pip install --no-cache-dir -r requirements.txt

echo "[build] running database migrations (alembic)"
FLASK_APP=app.py flask db upgrade

echo "[build] done"
