#!/usr/bin/env bash
set -e

pip install -r requirements.txt
FLASK_APP=app.py flask db upgrade
