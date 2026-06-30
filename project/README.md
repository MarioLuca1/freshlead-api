# FreshLead API

> Automated data arbitrage platform that collects newly registered business data from public sources, enriches it, and sells access via a REST API with usage-based billing.

---

## Table of Contents

- [Overview](#overview)
- [Quick Start](#quick-start)
- [Architecture](#architecture)
- [API Authentication](#api-authentication)
- [Subscription Plans](#subscription-plans)
- [API Endpoints](#api-endpoints)
- [Data Pipeline](#data-pipeline)
- [Development](#development)
- [Deployment](#deployment)
- [Monetization Guide](#monetization-guide)
- [Adding New Data Sources](#adding-new-data-sources)
- [Troubleshooting](#troubleshooting)

---

## Overview

FreshLead API is a fully automated data arbitrage engine built with **FastAPI** and **React**. It continuously scrapes newly registered business data from public government sources, enriches each record with industry classification (NAICS/SIC), geocoding, and contact signals, then monetizes access through a tiered subscription model backed by **Stripe**.

### Key Features

| Feature | Description |
|---------|-------------|
| **Automated Data Collection** | Daily scraping of newly registered business filings |
| **Data Enrichment** | Industry classification, address geocoding, contact signal detection |
| **REST API** | Fast, paginated, filterable access to millions of business records |
| **Usage-Based Billing** | Tiered subscription plans via Stripe (Free, Starter, Pro, Enterprise) |
| **API Key Management** | Self-serve API key creation, rotation, and revocation |
| **Rate Limiting** | Per-API-key token-bucket rate limiting via Redis |
| **Customer Dashboard** | React-based UI for managing keys, viewing usage, and subscriptions |
| **Admin Analytics** | Revenue metrics, usage stats, and user management endpoints |

### Technology Stack

| Layer | Technology |
|-------|------------|
| **Backend** | Python 3.11, FastAPI, SQLAlchemy 2.0, Celery |
| **Database** | PostgreSQL 15 |
| **Cache / Broker** | Redis 7 |
| **Frontend** | React 18, TypeScript, Tailwind CSS, Recharts |
| **Billing** | Stripe (subscriptions + webhooks) |
| **Task Queue** | Celery + Redis |
| **Deployment** | Docker, Docker Compose |

---

## Quick Start

### Prerequisites

- [Docker Engine](https://docs.docker.com/engine/install/) 24.0+
- [Docker Compose](https://docs.docker.com/compose/install/) v2.0+
- [Stripe account](https://dashboard.stripe.com/register) (for billing features)
- **Minimum 4GB RAM** available for Docker

### 1-Minute Setup

```bash
# 1. Clone the repository
git clone <repo-url> freshlead-api
cd freshlead-api

# 2. Copy environment template
cp .env.example .env

# 3. Generate a secure SECRET_KEY
bash scripts/generate-secret.sh
# Copy the generated key into your .env file

# 4. Add your Stripe keys to .env (optional — billing will be in test mode)
#    STRIPE_SECRET_KEY=sk_test_...
#    STRIPE_WEBHOOK_SECRET=whsec_...
#    STRIPE_PUBLISHABLE_KEY=pk_test_...

# 5. Start the entire stack
docker-compose up -d

# 6. Initialize the database (migrations + seed data)
bash scripts/init-db.sh
```

### Verify Installation

| Service | URL | Description |
|---------|-----|-------------|
| Customer Dashboard | http://localhost:3000 | React frontend |
| API Documentation | http://localhost:8000/docs | Interactive Swagger UI |
| API (root) | http://localhost:8000/health | Health check endpoint |
| PostgreSQL | `localhost:5432` | Database (if exposed) |
| Redis | `localhost:6379` | Cache / broker (if exposed) |

### Quick Test

```bash
# Check API health
curl http://localhost:8000/health

# Register a new user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "SecurePass123!", "first_name": "Jane", "last_name": "Doe"}'

# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "SecurePass123!"}'
```

---

## Architecture

```
+------------------------------------------------------------------+
|                         Client Browser                            |
|  +------------------+        +------------------+                |
|  |  Dashboard       |        |  API Consumer    |                |
|  |  localhost:3000  |        |  (your code)     |                |
|  +--------+---------+        +--------+---------+                |
+-----------|----------------------------|----------+
            |                            |
            v                            v
+-----------+---------+        +---------+-----------+
|   Nginx (port 80)   |        |  FastAPI (port 8000)|
|   (static files)    |        |  /api/v1/*          |
|                     |        |  JWT + API Key auth |
+-----------+---------+        +---------+-----------+
            |                            |
            |         Docker Network     |
            |     (freshlead-network)    |
            |                            |
            v                            v
+-----------+--------------------+-------+-----------+
|                    Celery + Redis                    |
|  +------------------+    +-----------------------+  |
|  | Celery Worker    |    | Redis (broker/cache)  |  |
|  | (scraping jobs)  |    | localhost:6379        |  |
|  +------------------+    +-----------------------+  |
|  +------------------+                               |
|  | Celery Beat      |                               |
|  | (daily schedule) |                               |
|  +------------------+                               |
+-----------------------------------------------------+
            |
            v
+------------------------+
| PostgreSQL 15          |
| localhost:5432         |
| business, user, usage  |
| subscription data      |
+------------------------+
            |
            v
+------------------------+
| Stripe API (external)  |
| billing, subscriptions |
| webhook events         |
+------------------------+
```

### Service Communication

1. **Dashboard** (`:3000`) — Static React SPA served by nginx. Calls API at `VITE_API_BASE_URL`.
2. **API** (`:8000`) — FastAPI server. Authenticates via JWT (dashboard) or API Key (programmatic).
3. **Worker** — Celery worker processes scraping and enrichment tasks from the Redis queue.
4. **Scheduler** — Celery beat triggers periodic tasks (daily scraping, enrichment).
5. **PostgreSQL** — Persistent storage for all business data, users, subscriptions, and usage logs.
6. **Redis** — Dual-purpose: Celery message broker + rate-limiting cache.
7. **Stripe** — External billing service. Webhooks update local subscription state.

---

## API Authentication

FreshLead API uses two authentication methods:

### 1. JWT Authentication (Dashboard)

Used by the React dashboard for user login and session management.

```bash
# Register
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "you@company.com", "password": "SecurePass123!", "first_name": "Jane", "last_name": "Doe"}'

# Login — returns access_token and refresh_token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "you@company.com", "password": "SecurePass123!"}'

# Use the access token
curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"
```

- Access tokens expire in **15 minutes**
- Refresh tokens expire in **7 days**

### 2. API Key Authentication (Programmatic Access)

Used for all `/api/v1/businesses/*` endpoints. API keys are managed through the dashboard.

**How to create an API key:**

1. Log in to the dashboard at http://localhost:3000
2. Navigate to **API Keys** page
3. Click **Create New Key**, give it a name
4. Copy the key immediately — it is shown only once

**How to use an API key:**

```bash
curl http://localhost:8000/api/v1/businesses \
  -H "X-API-Key: your-api-key-here"
```

**Rate limit headers** (included in every response):

| Header | Description |
|--------|-------------|
| `X-RateLimit-Limit` | Maximum requests per minute for your plan |
| `X-RateLimit-Remaining` | Requests remaining in current window |
| `X-RateLimit-Reset` | Unix timestamp when the limit resets |

**429 Too Many Requests** is returned when the limit is exceeded.

---

## Subscription Plans

| Plan | Monthly Price | API Calls / Month | Rate Limit | Best For |
|------|--------------|-------------------|------------|----------|
| **Free** | $0 | 100 | 10/min | Evaluation, prototyping |
| **Starter** | $49 | 1,000 | 60/min | Small teams, early products |
| **Pro** | $199 | 5,000 | 120/min | Growing businesses |
| **Enterprise** | $499 | 20,000 | 300/min | High-volume integrations |

### Plan Features

- **Free**: No credit card required, perfect for testing the API
- **Starter**: Email support, standard data freshness (daily)
- **Pro**: Priority support, enriched data (industry, geocoding), webhook notifications
- **Enterprise**: Dedicated support, SLA, custom data sources, bulk export

### Upgrading / Downgrading

1. Visit the dashboard **Subscription** page
2. Select your desired plan
3. Complete Stripe Checkout
4. Your new limits apply immediately

---

## API Endpoints

### Authentication

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| `POST` | `/api/v1/auth/register` | Create a new account | None |
| `POST` | `/api/v1/auth/login` | Log in, receive JWT | None |
| `POST` | `/api/v1/auth/refresh` | Refresh access token | Refresh token |
| `GET` | `/api/v1/auth/me` | Get current user profile | JWT |

### API Keys

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| `GET` | `/api/v1/keys` | List all your API keys | JWT |
| `POST` | `/api/v1/keys` | Create a new API key | JWT |
| `DELETE` | `/api/v1/keys/{id}` | Revoke an API key | JWT |
| `PATCH` | `/api/v1/keys/{id}` | Update key name or rate limit | JWT |

### Business Data (API Key required)

| Method | Endpoint | Description | Query Parameters |
|--------|----------|-------------|-----------------|
| `GET` | `/api/v1/businesses` | List all businesses (paginated) | `state`, `city`, `industry`, `entity_type`, `registration_date_from`, `registration_date_to`, `naics_code`, `page`, `limit`, `sort_by`, `sort_order` |
| `GET` | `/api/v1/businesses/{id}` | Get a single business by ID | — |
| `GET` | `/api/v1/businesses/search` | Full-text search | `q` (search term), `state`, `industry` |
| `GET` | `/api/v1/businesses/stats` | Aggregate statistics | `state`, `industry`, `date_from`, `date_to` |

### Billing

| Method | Endpoint | Description | Auth |
|--------|----------|-------------|------|
| `POST` | `/api/v1/billing/checkout` | Create Stripe Checkout session | JWT |
| `POST` | `/api/v1/billing/portal` | Create Stripe Customer Portal session | JWT |
| `POST` | `/api/v1/billing/webhook` | Stripe webhook handler | Stripe signature |

### Admin (Admin JWT required)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/admin/users` | List all registered users |
| `GET` | `/api/v1/admin/usage` | Platform-wide usage statistics |
| `GET` | `/api/v1/admin/revenue` | Revenue metrics and MRR |

### Example: Fetching Business Data

```bash
# List recent LLC registrations in California
curl "http://localhost:8000/api/v1/businesses?state=CA&entity_type=LLC&limit=10" \
  -H "X-API-Key: your-api-key-here"

# Search for restaurants
curl "http://localhost:8000/api/v1/businesses/search?q=restaurant&limit=5" \
  -H "X-API-Key: your-api-key-here"

# Get aggregate stats
curl "http://localhost:8000/api/v1/businesses/stats?state=NY&date_from=2024-01-01" \
  -H "X-API-Key: your-api-key-here"
```

### Example Response

```json
{
  "items": [
    {
      "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
      "business_name": "Acme Technologies LLC",
      "registration_number": "CA2024123456",
      "registration_date": "2024-01-15",
      "status": "active",
      "entity_type": "LLC",
      "naics_code": "541511",
      "industry": "Custom Computer Programming Services",
      "city": "San Francisco",
      "state": "CA",
      "zip_code": "94105",
      "phone": "+1-415-555-0100",
      "email": "contact@acmetech.example",
      "website": "https://acmetech.example",
      "confidence_score": 0.94,
      "data_source": "sample_generator"
    }
  ],
  "total": 15234,
  "page": 1,
  "limit": 10,
  "pages": 1524
}
```

---

## Data Pipeline

### How It Works

```
[Celery Beat] --(daily at midnight)--> [scrape_all_sources]
                                              |
                    +-------------------------+-------------------------+
                    |                         |                         |
            [scrape_source_A]          [scrape_source_B]         [enrich_businesses]
                    |                         |                         |
                    +-------------------------+-------------------------+
                                              |
                                              v
                                      [PostgreSQL: business table]
```

### Celery Tasks

| Task | Schedule | Description |
|------|----------|-------------|
| `scrape_all_sources` | Daily at 00:00 | Triggers all registered scrapers in parallel |
| `scrape_source_[name]` | On-demand | Individual scraper — fetches raw data from one source |
| `enrich_businesses` | Daily at 01:00 | Classifies industries, geocodes addresses |
| `generate_sample_data` | On-demand | Creates 1,000 realistic demo records |

### Adding a New Scraper

See the [Adding New Data Sources](#adding-new-data-sources) section below.

---

## Development

### Running Without Docker

```bash
# 1. Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start PostgreSQL and Redis locally (or use Docker for just these)
docker run -d --name pg -e POSTGRES_DB=freshlead_db -e POSTGRES_USER=freshlead -e POSTGRES_PASSWORD=changeme -p 5432:5432 postgres:15-alpine
docker run -d --name redis -p 6379:6379 redis:7-alpine

# 4. Set environment variables
export DATABASE_URL=postgresql+asyncpg://freshlead:changeme@localhost:5432/freshlead_db
export REDIS_URL=redis://localhost:6379/0
export SECRET_KEY=$(openssl rand -hex 32)
export ENVIRONMENT=development

# 5. Run migrations
alembic upgrade head

# 6. Seed subscription plans
python -m app.seeds.seed_plans

# 7. Start API server (auto-reload)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 8. In another terminal, start Celery worker
celery -A app.pipeline.tasks worker --loglevel=info

# 9. In another terminal, start Celery beat
celery -A app.pipeline.tasks beat --loglevel=info
```

### Running Tests

```bash
# Run all tests
docker-compose exec api pytest

# Run with verbose output
docker-compose exec api pytest -v

# Run a specific test file
docker-compose exec api pytest tests/test_businesses.py

# Run with coverage
docker-compose exec api pytest --cov=app --cov-report=html
```

### Adding Migrations

```bash
# Auto-generate migration from model changes
docker-compose exec api alembic revision --autogenerate -m "add new field to business"

# Apply migrations
docker-compose exec api alembic upgrade head

# Rollback one migration
docker-compose exec api alembic downgrade -1

# View current version
docker-compose exec api alembic current
```

### Dashboard Development

```bash
cd dashboard

# Install dependencies
npm install

# Start dev server (with hot reload)
npm run dev

# Build for production
npm run build

# Run type checks
npx tsc --noEmit
```

---

## Deployment

### Docker Compose (Recommended)

The included `docker-compose.yml` is production-ready with health checks, restart policies, and isolated networking.

```bash
# Production deployment
cp .env.example .env
# Edit .env with production values
DOCKER_TARGET=production docker-compose up -d

# Initialize database
bash scripts/init-db.sh
```

### AWS Deployment

```bash
# 1. Launch an EC2 instance (t3.medium or larger, Ubuntu 22.04)
# 2. Install Docker:
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker ubuntu

# 3. Clone and configure
git clone <repo-url> freshlead-api
cd freshlead-api
cp .env.example .env
# Edit .env with production values

# 4. Start services
docker-compose up -d

# 5. Initialize database
bash scripts/init-db.sh

# 6. Configure security group:
#    - Port 80 (HTTP) -> Dashboard
#    - Port 443 (HTTPS) -> API + Dashboard (via reverse proxy)
#    - Port 22 (SSH) -> Management

# 7. Set up nginx reverse proxy + SSL with Let's Encrypt
#    (see scripts/setup-nginx.sh for an example configuration)
```

### DigitalOcean / GCP / Azure

The Docker Compose setup works identically on any cloud provider:

1. Provision a VM with at least **2 vCPUs and 4GB RAM**
2. Install Docker and Docker Compose
3. Clone the repository and configure `.env`
4. Run `docker-compose up -d`
5. Place an nginx or Traefik reverse proxy in front for SSL termination
6. Configure Stripe webhook endpoint to `https://your-domain.com/api/v1/billing/webhook`

### Environment Checklist for Production

| Variable | How to Set |
|----------|-----------|
| `SECRET_KEY` | Run `./scripts/generate-secret.sh` |
| `STRIPE_SECRET_KEY` | Use live keys from Stripe Dashboard |
| `STRIPE_WEBHOOK_SECRET` | Create a webhook endpoint in Stripe Dashboard |
| `ENVIRONMENT` | Set to `production` |
| `DATABASE_URL` | Use a managed PostgreSQL instance (RDS, Cloud SQL) |
| `REDIS_URL` | Use a managed Redis instance (ElastiCache, MemoryStore) |
| `VITE_API_BASE_URL` | Point to your production API domain |

---

## Monetization Guide

### Setting Up Stripe

1. **Create a Stripe account** at https://dashboard.stripe.com/register
2. **Get your API keys** from the Developers section:
   - Publishable key (`pk_test_*` for test, `pk_live_*` for production)
   - Secret key (`sk_test_*` for test, `sk_live_*` for production)
3. **Add keys to `.env`**:
   ```
   STRIPE_SECRET_KEY=sk_test_...
   STRIPE_PUBLISHABLE_KEY=pk_test_...
   ```

### Configuring Products and Prices

1. In the Stripe Dashboard, go to **Products**
2. Create a product for each plan:
   - **Free** — Price: $0.00, Recurring monthly
   - **Starter** — Price: $49.00, Recurring monthly
   - **Pro** — Price: $199.00, Recurring monthly
   - **Enterprise** — Price: $499.00, Recurring monthly
3. Copy each **Price ID** (looks like `price_1ABC...`)
4. Update `app/seeds/seed_plans.py` with your actual Stripe Price IDs
5. Run the seeder: `make seed`

### Setting Up Webhooks

1. In Stripe Dashboard, go to **Developers > Webhooks**
2. Add an endpoint:
   - **Endpoint URL**: `https://your-domain.com/api/v1/billing/webhook`
   - **Events to listen to**:
     - `invoice.paid` — Subscription payment succeeded
     - `invoice.payment_failed` — Subscription payment failed
     - `customer.subscription.deleted` — Subscription canceled
3. Copy the **Signing secret** (`whsec_...`)
4. Add to `.env`: `STRIPE_WEBHOOK_SECRET=whsec_...`

### Monitoring Revenue

```bash
# View revenue metrics (admin endpoint)
curl http://localhost:8000/api/v1/admin/revenue \
  -H "Authorization: Bearer <admin-jwt-token>"
```

Response:
```json
{
  "monthly_recurring_revenue": 12450,
  "active_subscriptions": 42,
  "revenue_by_plan": {
    "Starter": 2940,
    "Pro": 7960,
    "Enterprise": 1550
  }
}
```

### Switching to Live Mode

1. Replace all `sk_test_` keys with `sk_live_` keys in `.env`
2. Update Price IDs in seed_plans.py to live price IDs
3. Update webhook endpoint URL to production domain
4. Restart: `docker-compose restart`

---

## Adding New Data Sources

### Step-by-Step Guide

#### 1. Create a New Scraper Module

```python
# app/pipeline/scrapers/secretary_of_state_ca.py

from datetime import datetime, timedelta
from typing import List
from app.pipeline.scrapers.base import BaseScraper
from app.schemas.business import BusinessCreate


class CaliforniaSOSIngester(BaseScraper):
    """Ingests newly registered business data from California
    Secretary of State filings."""

    name = "ca_secretary_of_state"
    source_url = "https://businesssearch.sos.ca.gov/"
    frequency = "daily"  # How often this scraper runs

    async def fetch(self, date_from: datetime, date_to: datetime) -> List[BusinessCreate]:
        """Fetch raw records from the source for the given date range."""
        # TODO: Implement actual scraping logic
        # This typically involves:
        #   1. Authenticating with the source (if needed)
        #   2. Constructing search queries for the date range
        #   3. Parsing HTML/JSON responses
        #   4. Extracting structured business data
        records = []
        # ... scraping logic ...
        return records

    async def parse(self, raw_data: dict) -> BusinessCreate:
        """Parse a single raw record into a BusinessCreate schema."""
        return BusinessCreate(
            business_name=raw_data.get("entity_name"),
            registration_number=raw_data.get("file_number"),
            registration_date=datetime.strptime(raw_data["file_date"], "%m/%d/%Y").date(),
            status=raw_data.get("status", "active"),
            entity_type=raw_data.get("entity_type", "Unknown"),
            city=raw_data.get("city"),
            state="CA",
            zip_code=raw_data.get("zip"),
            data_source=self.name,
            confidence_score=0.85,
        )
```

#### 2. Register the Scraper

```python
# app/pipeline/scrapers/__init__.py

from app.pipeline.scrapers.base import BaseScraper
from app.pipeline.scrapers.sample_generator import SampleDataGenerator
from app.pipeline.scrapers.secretary_of_state_ca import CaliforniaSOSIngester

# Register all scrapers here
ALL_SCRAPERS: List[type[BaseScraper]] = [
    SampleDataGenerator,
    CaliforniaSOSIngester,  # <-- Add your scraper here
]


def get_scraper(name: str) -> BaseScraper:
    """Get a scraper instance by name."""
    for scraper_class in ALL_SCRAPERS:
        if scraper_class.name == name:
            return scraper_class()
    raise ValueError(f"No scraper found with name: {name}")


def list_scrapers() -> List[type[BaseScraper]]:
    """List all registered scrapers."""
    return ALL_SCRAPERS
```

#### 3. Add Celery Task

```python
# app/pipeline/tasks.py

from celery import shared_task
from app.pipeline.scrapers import get_scraper

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def scrape_source_ca_sos(self):
    """Scrape California Secretary of State business filings."""
    try:
        scraper = get_scraper("ca_secretary_of_state")
        records = scraper.fetch_last_24h()
        for record in records:
            # Save to database
            pass
        return {"status": "success", "records": len(records)}
    except Exception as exc:
        raise self.retry(exc=exc)
```

#### 4. Add to Beat Schedule

```python
# In your Celery beat configuration (typically in app/pipeline/tasks.py
# or a dedicated celeryconfig.py):

beat_schedule = {
    "scrape-all-sources": {
        "task": "app.pipeline.tasks.scrape_all_sources",
        "schedule": crontab(hour=0, minute=0),  # Daily at midnight
    },
    "scrape-ca-sos": {
        "task": "app.pipeline.tasks.scrape_source_ca_sos",
        "schedule": crontab(hour=1, minute=0),  # Daily at 1 AM
    },
    "enrich-businesses": {
        "task": "app.pipeline.tasks.enrich_businesses",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
    },
}
```

#### 5. Test Your Scraper

```bash
# Run the scraper task manually
docker-compose exec worker celery -A app.pipeline.tasks call app.pipeline.tasks.scrape_source_ca_sos

# Watch the logs
docker-compose logs -f worker
```

### Scraper Best Practices

| Practice | Why |
|----------|-----|
| **Respect rate limits** | Add delays between requests; use `asyncio.sleep()` |
| **Handle pagination** | Most sources return paginated results |
| **Set confidence scores** | Lower scores for less reliable sources |
| **Store raw data** | Keep original responses for debugging |
| **Use retries with backoff** | Network sources are flaky |
| **Add logging** | Log each request/response for auditability |
| **Handle errors gracefully** | Don't let one bad record crash the entire run |

---

## Troubleshooting

### Container Issues

| Symptom | Cause | Solution |
|---------|-------|----------|
| `docker-compose up` fails | Port conflict | Check ports 8000, 3000, 5432, 6379 aren't in use: `lsof -i :8000` |
| API container keeps restarting | DB not ready | Wait for postgres healthcheck: `docker-compose logs postgres` |
| Worker healthcheck fails | Celery can't reach Redis | Check `REDIS_URL` in `.env`; verify redis container is healthy |
| Dashboard shows blank page | API URL misconfigured | Check `VITE_API_BASE_URL` in `.env` matches your API URL |

### Database Issues

| Symptom | Cause | Solution |
|---------|-------|----------|
| `alembic upgrade head` fails | DB not running | Start postgres: `docker-compose up -d postgres` |
| Migration conflict | Multiple dev branches | Run `alembic merge heads` to resolve |
| Connection refused | Wrong DATABASE_URL | Verify host is `postgres` (Docker network name), not `localhost` |
| Data not persisting | Volume not mounted | Check `postgres_data` volume in `docker-compose.yml` |

### Authentication Issues

| Symptom | Cause | Solution |
|---------|-------|----------|
| `401 Unauthorized` | Missing/expired JWT | Log in again to get a fresh token |
| `403 Forbidden` | Insufficient permissions | Check your subscription plan and API key |
| `429 Too Many Requests` | Rate limit exceeded | Wait for the limit reset window; upgrade your plan |
| API key not working | Key revoked or inactive | Check key status in dashboard; create a new one |

### Stripe Issues

| Symptom | Cause | Solution |
|---------|-------|----------|
| Checkout fails | Wrong Stripe keys | Verify `STRIPE_SECRET_KEY` starts with `sk_test_` (test) or `sk_live_` (live) |
| Webhook not received | Wrong webhook URL | Ensure the endpoint URL is publicly accessible |
| Signature verification fails | Wrong webhook secret | Copy the correct signing secret from Stripe Dashboard |
| Plan not found | Price IDs don't match | Run `make seed` after updating Price IDs |

### Performance Issues

| Symptom | Cause | Solution |
|---------|-------|----------|
| Slow API responses | Large result sets | Use pagination (`limit=20`); add filters |
| High memory usage | Unbounded query results | Add `LIMIT` to all list endpoints |
| Worker backlog | Too many tasks | Increase worker concurrency or add more workers |
| Redis memory full | Unbounded cache growth | Set `maxmemory-policy allkeys-lru` in redis config |

### Getting Help

- Check the logs: `docker-compose logs -f <service>`
- Check the API docs: http://localhost:8000/docs
- Review the `.env` configuration
- Run health checks: `make health`
- Open an issue on the repository

---

## Makefile Command Reference

| Command | Description |
|---------|-------------|
| `make up` | Start all services in the background |
| `make down` | Stop all services |
| `make build` | Rebuild all Docker images |
| `make logs` | Follow API logs |
| `make logs-all` | Follow all service logs |
| `make status` | Show running containers |
| `make migrate` | Run database migrations |
| `make makemigrations msg="description"` | Create a new migration |
| `make seed` | Seed subscription plans |
| `make init` | Full database initialization |
| `make shell` | Open a bash shell in the API container |
| `make test` | Run test suite |
| `make secret` | Generate a new SECRET_KEY |
| `make clean` | Stop and remove all containers, networks, volumes |
| `make reset` | Full reset: clean, build, up, and initialize |
| `make health` | Check health of all services |
| `make prod-up` | Start in production mode |
| `make dev-up` | Start only backend services (no dashboard) |

---

## License

This project is proprietary software. All rights reserved.

---

*Built with Python 3.11, FastAPI, React, and Docker.*
