#!/usr/bin/env bash
# =============================================================================
# FreshLead API — Database Initialization Script
# =============================================================================
# Runs migrations and seeds the database with default subscription plans.
# Usage: ./scripts/init-db.sh
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
API_CONTAINER="freshlead-api"

echo "=========================================="
echo " FreshLead API — Database Initialization"
echo "=========================================="

# --- Verify API container is running -----------------------------------------
if ! docker ps --format '{{.Names}}' | grep -q "^${API_CONTAINER}$"; then
    echo ""
    echo "ERROR: API container '${API_CONTAINER}' is not running."
    echo ""
    echo "Start the stack first with one of:"
    echo "  docker-compose up -d"
    echo "  make up"
    echo ""
    exit 1
fi

# --- Wait for database to be ready -------------------------------------------
echo ""
echo "[1/3] Waiting for database..."
docker-compose exec -T postgres \
    sh -c 'until pg_isready -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"; do sleep 1; done' \
    2>/dev/null || true

echo "      Database is ready."

# --- Run Alembic migrations --------------------------------------------------
echo ""
echo "[2/3] Running database migrations..."
docker-compose exec api alembic upgrade head

# --- Seed default data -------------------------------------------------------
echo ""
echo "[3/3] Seeding subscription plans..."
docker-compose exec api python -m app.seeds.seed_plans

echo ""
echo "=========================================="
echo " Database initialization complete!"
echo "=========================================="
