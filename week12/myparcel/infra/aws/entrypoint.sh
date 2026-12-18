#!/bin/sh
# Seed the ephemeral demo database, then serve the API.
# APP_ENV=development is scoped to the seed process only; the server runs as "demo".
set -eu

cd /app/backend

if [ -z "${DATABASE_URL:-}" ]; then
    echo "DATABASE_URL is required." >&2
    exit 1
fi

APP_ENV=development python seed.py
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
