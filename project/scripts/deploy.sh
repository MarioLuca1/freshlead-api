#!/usr/bin/env bash
# =============================================================================
# FreshLead API — Production Deployment Script
# =============================================================================
# One-click deployment for VPS (DigitalOcean, Linode, AWS EC2, etc.).
#
# WHAT THIS SCRIPT DOES:
#   1. Checks prerequisites (Docker, Docker Compose, git)
#   2. Prompts for domain name
#   3. Prompts for environment variables (Stripe, email, etc.)
#   4. Generates a secure SECRET_KEY
#   5. Creates .env file from template
#   6. Pulls latest code from git (optional)
#   7. Builds and starts all services with docker-compose.prod.yml
#   8. Runs database migrations (Alembic)
#   9. Seeds initial subscription plan data
#  10. Sets up SSL certificates via Let's Encrypt
#  11. Displays success message with URLs and next steps
#
# USAGE:
#   chmod +x scripts/deploy.sh
#   ./scripts/deploy.sh
#
# NOTE: If scripts/deploy.sh is not executable, run:
#   bash scripts/deploy.sh
#
# REQUIREMENTS:
#   - Ubuntu 20.04/22.04/24.04 or Debian 11/12 (other distros may work)
#   - Docker Engine 24.0+
#   - Docker Compose v2+
#   - Git
#   - Ports 80 and 443 open in firewall
#   - Domain DNS pointing to this server's IP
#
# FOOlPROOF: Interactive prompts guide you through every step.
# =============================================================================

set -euo pipefail

# ---------------------------------------------------------------------------
# Script Paths
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${PROJECT_DIR}/docker-compose.prod.yml"
ENV_FILE="${PROJECT_DIR}/.env"

# ---------------------------------------------------------------------------
# Colors
# ---------------------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ---------------------------------------------------------------------------
# Logging Helpers
# ---------------------------------------------------------------------------
log_info()     { echo -e "${BLUE}[INFO]${NC}    $*"; }
log_success()  { echo -e "${GREEN}[OK]${NC}      $*"; }
log_warn()     { echo -e "${YELLOW}[WARN]${NC}    $*"; }
log_error()    { echo -e "${RED}[ERROR]${NC}   $*"; }
log_section()  { echo -e "\n${BOLD}${CYAN}━━━ $* ━━━${NC}\n"; }
log_prompt()   { echo -e -n "${BOLD}${YELLOW}▶${NC} $* "; }

# ---------------------------------------------------------------------------
# Trap: cleanup on exit
# ---------------------------------------------------------------------------
cleanup() {
    local exit_code=$?
    if [[ $exit_code -ne 0 ]]; then
        echo ""
        log_error "Deployment failed with exit code $exit_code"
        echo ""
        echo -e "${YELLOW}Troubleshooting:${NC}"
        echo "  - Check logs:        docker compose -f ${COMPOSE_FILE} logs"
        echo "  - Check API logs:    docker compose -f ${COMPOSE_FILE} logs api"
        echo "  - Check nginx logs:  docker compose -f ${COMPOSE_FILE} logs nginx"
        echo "  - Check .env file:   cat ${ENV_FILE}"
        echo "  - Manual start:      docker compose -f ${COMPOSE_FILE} up -d"
        echo ""
        echo -e "${YELLOW}For help, visit:${NC} https://github.com/your-org/freshlead-api/issues"
    fi
}
trap cleanup EXIT

# ###########################################################################
# STEP 0: Banner
# ###########################################################################
clear
cat <<'BANNER'
  _____                _       _     _       _      ____ ___ 
 |  ___|__ _ __   __ _| | ___ | |_  (_) __ _| |__  |  _ \__ \
 | |_ / _ \ '_ \ / _` | |/ _ \| __| | |/ _` | '_ \ | | | |/ /
 |  _|  __/ | | | (_| | | (_) | |_  | | (_| | | | || |_| |_|
 |_|  \___|_| |_|\__, |_|\___/ \__| |_|\__, |_| |_|____ (_) 
                 |___/                 |___/           
BANNER
echo -e "${CYAN}  B2B Data-as-a-Service — Production Deployment${NC}"
echo -e "${CYAN}  Version: 1.0.0${NC}"
echo ""
echo "===================================================================="
echo "  This script will guide you through deploying FreshLead API"
echo "  to your VPS with Docker Compose, nginx, and free SSL."
echo "===================================================================="
echo ""

# ###########################################################################
# STEP 1: Prerequisites Check
# ###########################################################################
log_section "STEP 1: Checking Prerequisites"

# -- Docker ---------------------------------------------------------------
log_info "Checking Docker..."
if ! command -v docker &>/dev/null; then
    log_warn "Docker not found. Installing Docker..."
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker "${USER}" || true
    log_success "Docker installed. You may need to log out and back in."
    echo ""
    log_error "Please log out and log back in for Docker permissions to take effect."
    log_error "Then re-run this script."
    exit 1
fi
DOCKER_VERSION=$(docker --version 2>/dev/null | awk '{print $3}' | tr -d ',')
log_success "Docker ${DOCKER_VERSION} is installed"

# -- Docker Compose v2 ----------------------------------------------------
log_info "Checking Docker Compose..."
if docker compose version &>/dev/null; then
    COMPOSE_CMD="docker compose"
    COMPOSE_VERSION=$(docker compose version --short 2>/dev/null)
    log_success "Docker Compose v2 (${COMPOSE_VERSION}) is installed"
elif docker-compose version &>/dev/null; then
    COMPOSE_CMD="docker-compose"
    COMPOSE_VERSION=$(docker-compose version --short 2>/dev/null)
    log_success "Docker Compose (${COMPOSE_VERSION}) is installed"
else
    log_error "Docker Compose is not installed."
    echo "Install it with: sudo apt-get install docker-compose-plugin"
    exit 1
fi

# -- Git ------------------------------------------------------------------
log_info "Checking Git..."
if ! command -v git &>/dev/null; then
    log_warn "Git not found. Installing..."
    sudo apt-get update && sudo apt-get install -y git
fi
GIT_VERSION=$(git --version 2>/dev/null | awk '{print $3}')
log_success "Git ${GIT_VERSION} is installed"

# -- Ports 80 and 443 -----------------------------------------------------
log_info "Checking port availability..."
if ss -tlnp | grep -q ':80 '; then
    log_warn "Port 80 is already in use by another process:"
    ss -tlnp | grep ':80 '
    log_info "The deployment may fail. Stop the conflicting service first."
    read -p "Continue anyway? [y/N]: " -n 1 -r
    echo ""
    [[ ! $REPLY =~ ^[Yy]$ ]] && exit 1
else
    log_success "Port 80 is available"
fi

if ss -tlnp | grep -q ':443 '; then
    log_warn "Port 443 is already in use by another process:"
    ss -tlnp | grep ':443 '
    log_info "The deployment may fail. Stop the conflicting service first."
    read -p "Continue anyway? [y/N]: " -n 1 -r
    echo ""
    [[ ! $REPLY =~ ^[Yy]$ ]] && exit 1
else
    log_success "Port 443 is available"
fi

# -- Project directory ----------------------------------------------------
log_info "Checking project directory..."
if [[ ! -f "$COMPOSE_FILE" ]]; then
    log_error "Production compose file not found: ${COMPOSE_FILE}"
    log_info "Make sure you're running this script from the project root."
    exit 1
fi
log_success "Project directory looks good"

# ###########################################################################
# STEP 2: Domain Name
# ###########################################################################
log_section "STEP 2: Domain Configuration"

echo "You need a domain name pointing to this server's IP address."
echo "Example: api.yourcompany.com"
echo ""
echo "Current server IP addresses:"
hostname -I 2>/dev/null || echo "  (could not determine)"
echo ""

log_prompt "Enter your domain name (e.g., freshlead.dev):"
read -r DOMAIN_NAME

# Validate domain name (basic check)
if [[ -z "$DOMAIN_NAME" ]]; then
    log_error "Domain name cannot be empty."
    exit 1
fi

# Remove http:// or https:// prefix if included
DOMAIN_NAME="${DOMAIN_NAME#http://}"
DOMAIN_NAME="${DOMAIN_NAME#https://}"
DOMAIN_NAME="${DOMAIN_NAME%/}"

log_success "Domain set to: ${DOMAIN_NAME}"

# ###########################################################################
# STEP 3: Environment Variables
# ###########################################################################
log_section "STEP 3: Environment Configuration"

echo "We'll now configure your production environment variables."
echo "Press ENTER to accept defaults (shown in [brackets])."
echo ""

# Helper to prompt with default
prompt_with_default() {
    local var_name="$1"
    local prompt_text="$2"
    local default_value="$3"
    local is_secret="${4:-false}"
    local user_input

    if [[ "$is_secret" == "true" ]]; then
        log_prompt "${prompt_text}"
        [[ -n "$default_value" ]] && echo -e -n "${YELLOW}[default: ${default_value}]${NC} "
        read -rs user_input
        echo ""  # Newline after hidden input
    else
        log_prompt "${prompt_text}"
        [[ -n "$default_value" ]] && echo -e -n "${YELLOW}[${default_value}]${NC} "
        read -r user_input
    fi

    # Use default if empty
    if [[ -z "$user_input" && -n "$default_value" ]]; then
        user_input="$default_value"
    fi

    echo "$user_input"
}

# -- PostgreSQL -----------------------------------------------------------
echo -e "${BOLD}PostgreSQL Database:${NC}"
POSTGRES_DB=$(prompt_with_default "POSTGRES_DB" "Database name" "freshlead_db")
POSTGRES_USER=$(prompt_with_default "POSTGRES_USER" "Database username" "freshlead")
POSTGRES_PASSWORD=$(prompt_with_default "POSTGRES_PASSWORD" "Database password (min 16 chars recommended)" "" "true")
if [[ -z "$POSTGRES_PASSWORD" ]]; then
    POSTGRES_PASSWORD=$(openssl rand -base64 24 | tr -dc 'a-zA-Z0-9' | head -c 24)
    log_info "Generated random database password"
fi

# -- Redis ----------------------------------------------------------------
echo ""
echo -e "${BOLD}Redis Cache/Broker:${NC}"
REDIS_PASSWORD=$(prompt_with_default "REDIS_PASSWORD" "Redis password (optional but recommended)" "" "true")

# -- Secret Key -----------------------------------------------------------
echo ""
echo -e "${BOLD}Application Security:${NC}"
log_info "Generating secure SECRET_KEY..."
SECRET_KEY=$(openssl rand -hex 32 2>/dev/null || head -c 32 /dev/urandom | xxd -p -c 64)
log_success "SECRET_KEY generated"

# -- Stripe ---------------------------------------------------------------
echo ""
echo -e "${BOLD}Stripe (Billing & Payments):${NC}"
echo "Get your API keys from: https://dashboard.stripe.com/apikeys"
echo "Leave blank to skip (billing features will be disabled)."
echo ""
STRIPE_SECRET_KEY=$(prompt_with_default "STRIPE_SECRET_KEY" "Stripe Secret Key (sk_...)" "" "true")
STRIPE_WEBHOOK_SECRET=$(prompt_with_default "STRIPE_WEBHOOK_SECRET" "Stripe Webhook Secret (whsec_...)" "" "true")
STRIPE_PUBLISHABLE_KEY=$(prompt_with_default "STRIPE_PUBLISHABLE_KEY" "Stripe Publishable Key (pk_...)" "" "true")

# -- Email ----------------------------------------------------------------
echo ""
echo -e "${BOLD}Email (for SSL & Notifications):${NC}"
EMAIL=$(prompt_with_default "EMAIL" "Your email address (for Let's Encrypt notifications)" "")

# -- Log Level ------------------------------------------------------------
echo ""
echo -e "${BOLD}Application Settings:${NC}"
LOG_LEVEL=$(prompt_with_default "LOG_LEVEL" "Log level (DEBUG/INFO/WARNING/ERROR)" "INFO")

# ###########################################################################
# STEP 4: Generate .env File
# ###########################################################################
log_section "STEP 4: Generating .env File"

# Build the .env file
cat > "$ENV_FILE" << ENVEOF
# =============================================================================
# FreshLead API — Production Environment Variables
# =============================================================================
# ⚠️  WARNING: This file contains sensitive secrets.
# NEVER commit this file to version control.
# Keep a secure backup in a password manager.
# =============================================================================

# ---------------------------------------------------------------------------
# Domain
# ---------------------------------------------------------------------------
DOMAIN_NAME=${DOMAIN_NAME}

# ---------------------------------------------------------------------------
# Database (PostgreSQL)
# ---------------------------------------------------------------------------
POSTGRES_DB=${POSTGRES_DB}
POSTGRES_USER=${POSTGRES_USER}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
DATABASE_URL=postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}

# ---------------------------------------------------------------------------
# Redis (Cache & Task Broker)
# ---------------------------------------------------------------------------
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0
REDIS_PASSWORD=${REDIS_PASSWORD}

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
# Secret key for JWT tokens and session management.
# Generated automatically by deploy.sh — keep it safe!
SECRET_KEY=${SECRET_KEY}

# ---------------------------------------------------------------------------
# Stripe — Billing & Subscriptions
# ---------------------------------------------------------------------------
# Get your keys at: https://dashboard.stripe.com/apikeys
STRIPE_SECRET_KEY=${STRIPE_SECRET_KEY}
STRIPE_WEBHOOK_SECRET=${STRIPE_WEBHOOK_SECRET}
STRIPE_PUBLISHABLE_KEY=${STRIPE_PUBLISHABLE_KEY}

# ---------------------------------------------------------------------------
# API Server
# ---------------------------------------------------------------------------
API_HOST=0.0.0.0
API_PORT=8000

# ---------------------------------------------------------------------------
# Frontend Dashboard
# ---------------------------------------------------------------------------
# The dashboard will connect to the API through the nginx proxy
VITE_API_BASE_URL=https://${DOMAIN_NAME}/api/v1

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------
ENVIRONMENT=production
LOG_LEVEL=${LOG_LEVEL}

# Docker build target
DOCKER_TARGET=production
ENVEOF

chmod 600 "$ENV_FILE"
log_success ".env file created at: ${ENV_FILE}"
log_info "File permissions set to 600 (owner read/write only)"

# ###########################################################################
# STEP 5: Git Pull (Optional)
# ###########################################################################
log_section "STEP 5: Code Update"

log_prompt "Pull latest code from git? [y/N]: "
read -r DO_GIT_PULL
if [[ "$DO_GIT_PULL" =~ ^[Yy]$ ]]; then
    cd "$PROJECT_DIR"
    log_info "Pulling latest code..."
    git pull origin main || git pull origin master || log_warn "Git pull failed (may be a local repo)"
    log_success "Code updated"
else
    log_info "Skipping git pull"
fi

# ###########################################################################
# STEP 6: Build & Start Services
# ###########################################################################
log_section "STEP 6: Building & Starting Services"

cd "$PROJECT_DIR"

# Export env vars so compose can read them
set -a
source "$ENV_FILE"
set +a

log_info "Building production images (this may take a few minutes)..."
$COMPOSE_CMD -f "$COMPOSE_FILE" build --no-cache

log_info "Starting all services..."
$COMPOSE_CMD -f "$COMPOSE_FILE" up -d

log_info "Waiting for services to be healthy..."
# Wait for postgres and redis
sleep 5

# Check health
for service in postgres redis api; do
    for i in {1..30}; do
        if $COMPOSE_CMD -f "$COMPOSE_FILE" ps "$service" | grep -q "healthy"; then
            log_success "${service} is healthy"
            break
        fi
        if [[ $i -eq 30 ]]; then
            log_warn "${service} may not be fully healthy yet — continuing anyway"
        fi
        sleep 2
    done
done

# ###########################################################################
# STEP 7: Database Migrations
# ###########################################################################
log_section "STEP 7: Running Database Migrations"

log_info "Waiting for database to be fully ready..."
sleep 5

log_info "Running Alembic migrations..."
$COMPOSE_CMD -f "$COMPOSE_FILE" exec -T api alembic upgrade head

if [[ $? -eq 0 ]]; then
    log_success "Database migrations completed"
else
    log_warn "Migration command returned non-zero — checking if database is already at latest version..."
fi

# ###########################################################################
# STEP 8: Seed Initial Data
# ###########################################################################
log_section "STEP 8: Seeding Initial Data"

log_info "Seeding subscription plans..."
$COMPOSE_CMD -f "$COMPOSE_FILE" exec -T api python -m app.seeds.seed_plans
log_success "Subscription plans seeded"

# ###########################################################################
# STEP 9: SSL Certificate Setup
# ###########################################################################
log_section "STEP 9: Setting Up SSL Certificates"

echo "Obtaining SSL certificate from Let's Encrypt for: ${DOMAIN_NAME}"
echo ""

SSL_SCRIPT="${PROJECT_DIR}/nginx/init-letsencrypt.sh"
if [[ -x "$SSL_SCRIPT" ]]; then
    "$SSL_SCRIPT" "$DOMAIN_NAME" "$EMAIL"
else
    log_error "SSL initialization script not found or not executable: ${SSL_SCRIPT}"
    log_info "You can set up SSL manually later by running:"
    echo "  bash nginx/init-letsencrypt.sh ${DOMAIN_NAME} ${EMAIL}"
fi

# ###########################################################################
# STEP 10: Verify Deployment
# ###########################################################################
log_section "STEP 10: Verifying Deployment"

sleep 3

# Check if services are running
echo ""
echo "Service Status:"
echo "---------------"
$COMPOSE_CMD -f "$COMPOSE_FILE" ps

# Test health endpoints
echo ""
log_info "Testing health endpoint..."
if curl -sf http://localhost/api/health &>/dev/null; then
    log_success "API health check passed (HTTP)"
else
    log_warn "API health check via HTTP failed — checking directly..."
    $COMPOSE_CMD -f "$COMPOSE_FILE" exec -T api curl -sf http://localhost:8000/health &>/dev/null && \
        log_success "API is responding internally"
fi

# ###########################################################################
# SUCCESS!
# ###########################################################################
echo ""
echo ""
cat <<SUCCESS
================================================================================
   ${GREEN}${BOLD}🚀 FreshLead API Successfully Deployed!${NC}
================================================================================

  ${BOLD}Dashboard:${NC}    https://${DOMAIN_NAME}
  ${BOLD}API Base:${NC}     https://${DOMAIN_NAME}/api/v1
  ${BOLD}Health:${NC}       https://${DOMAIN_NAME}/api/health
  ${BOLD}API Docs:${NC}     https://${DOMAIN_NAME}/docs

--------------------------------------------------------------------------------
  ${BOLD}Quick Commands:${NC}
--------------------------------------------------------------------------------
  View logs:          ${CYAN}docker compose -f ${COMPOSE_FILE} logs -f${NC}
  API logs:           ${CYAN}docker compose -f ${COMPOSE_FILE} logs -f api${NC}
  Restart:            ${CYAN}docker compose -f ${COMPOSE_FILE} restart${NC}
  Stop:               ${CYAN}docker compose -f ${COMPOSE_FILE} down${NC}
  Database shell:     ${CYAN}docker compose -f ${COMPOSE_FILE} exec postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}${NC}
  Redis CLI:          ${CYAN}docker compose -f ${COMPOSE_FILE} exec redis redis-cli${NC}
  Renew SSL:          ${CYAN}docker compose -f ${COMPOSE_FILE} run --rm certbot certbot renew${NC}

--------------------------------------------------------------------------------
  ${BOLD}Next Steps:${NC}
--------------------------------------------------------------------------------
  1. Open https://${DOMAIN_NAME} in your browser
  2. Create your first admin account via the registration endpoint
  3. Configure your Stripe webhook endpoint:
     ${CYAN}https://${DOMAIN_NAME}/api/v1/billing/webhook${NC}
  4. Set up DNS records for any additional subdomains
  5. Configure automated backups for PostgreSQL data

--------------------------------------------------------------------------------
  ${BOLD}Important Files:${NC}
--------------------------------------------------------------------------------
  Environment:        ${ENV_FILE}  (⚠️ keep secret!)
  Compose file:       ${COMPOSE_FILE}
  nginx config:       ${PROJECT_DIR}/nginx/nginx.conf
  SSL certs:          /var/lib/docker/volumes/project_certbot_conf (Docker volume)
  Database data:      /var/lib/docker/volumes/project_postgres_data (Docker volume)

--------------------------------------------------------------------------------
  ${BOLD}SSL Certificate:${NC}
--------------------------------------------------------------------------------
  Auto-renewal is configured via cron (twice daily).
  To test renewal:    ${CYAN}bash ${PROJECT_DIR}/scripts/renew-certs.sh --dry-run${NC}

================================================================================
  ${YELLOW}Support:${NC} For help, visit https://github.com/your-org/freshlead-api
================================================================================
SUCCESS

# Save deployment info
DEPLOY_INFO="${PROJECT_DIR}/.deploy-info"
cat > "$DEPLOY_INFO" <<INFOEOF
# FreshLead API Deployment Info
# Generated: $(date '+%Y-%m-%d %H:%M:%S')
# DO NOT commit this file.

DOMAIN_NAME=${DOMAIN_NAME}
EMAIL=${EMAIL}
DEPLOYED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
COMPOSE_CMD=${COMPOSE_CMD}
COMPOSE_FILE=${COMPOSE_FILE}
INFOEOF

chmod 600 "$DEPLOY_INFO"
log_info "Deployment info saved to: ${DEPLOY_INFO}"
