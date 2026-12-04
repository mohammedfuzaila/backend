#!/usr/bin/env bash
# Render build script for FastAPI backend
set -o errexit

echo "=== Installing dependencies ==="
pip install --upgrade -r requirements.txt

echo "=== Running Alembic database migrations ==="
alembic upgrade head

echo "=== Build complete! ==="
