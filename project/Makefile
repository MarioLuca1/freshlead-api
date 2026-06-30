# =============================================================================
# FreshLead API — Makefile Convenience Commands
# =============================================================================

.PHONY: up down build logs migrate seed shell test status clean init secret

# ---------------------------------------------------------------------------
# Docker Compose Lifecycle
# ---------------------------------------------------------------------------

up:
	docker-compose up -d

down:
	docker-compose down

build:
	docker-compose build

status:
	docker-compose ps

# View API logs (follow mode)
logs:
	docker-compose logs -f api

# View all service logs
logs-all:
	docker-compose logs -f

# View worker logs
logs-worker:
	docker-compose logs -f worker

# View scheduler logs
logs-scheduler:
	docker-compose logs -f scheduler

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

migrate:
	docker-compose exec api alembic upgrade head

# Create a new migration
makemigrations:
	docker-compose exec api alembic revision --autogenerate -m "$(msg)"

seed:
	docker-compose exec api python -m app.seeds.seed_plans

init:
	bash scripts/init-db.sh

# ---------------------------------------------------------------------------
# Development
# ---------------------------------------------------------------------------

shell:
	docker-compose exec api bash

test:
	docker-compose exec api pytest

test-verbose:
	docker-compose exec api pytest -v

# Generate a new SECRET_KEY
secret:
	bash scripts/generate-secret.sh

# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

clean:
	docker-compose down -v --remove-orphans

prune:
	docker system prune -f

# Full reset: stop, remove volumes, rebuild, init
reset: clean build up
	sleep 5
	bash scripts/init-db.sh

# ---------------------------------------------------------------------------
# Deployment Helpers
# ---------------------------------------------------------------------------

prod-up:
	DOCKER_TARGET=production docker-compose up -d

dev-up:
	DOCKER_TARGET=development docker-compose up -d api postgres redis worker scheduler

# Pull latest images and restart
update:
	docker-compose pull
	docker-compose up -d

# Health check all services
health:
	@echo "=== Service Health Status ==="
	@docker-compose ps
	@echo ""
	@echo "=== API Health ==="
	@curl -s http://localhost:8000/health || echo "API not reachable"
