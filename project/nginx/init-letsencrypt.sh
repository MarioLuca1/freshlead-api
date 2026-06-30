#!/usr/bin/env bash
# =============================================================================
# FreshLead API — Let's Encrypt SSL Certificate Initializer
# =============================================================================
# This script:
#   1. Generates DH parameters for perfect forward secrecy
#   2. Obtains an initial SSL certificate from Let's Encrypt
#   3. Configures automatic renewal via cron
#   4. Handles the nginx certbot webroot challenge
#
# USAGE:
#   chmod +x nginx/init-letsencrypt.sh
#   ./nginx/init-letsencrypt.sh <domain_name> [email]
#
# EXAMPLE:
#   ./nginx/init-letsencrypt.sh freshlead.dev admin@freshlead.dev
#
# IDEMPOTENT: Safe to run multiple times — skips existing certificates.
# =============================================================================

set -euo pipefail

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${PROJECT_DIR}/docker-compose.prod.yml"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
log_info() { echo -e "${BLUE}[INFO]${NC}  $*"; }
log_success() { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# Check if a command exists
command_exists() { command -v "$1" &>/dev/null; }

# Show usage
usage() {
    echo "Usage: $0 <domain_name> [email]"
    echo ""
    echo "Arguments:"
    echo "  domain_name   Your fully qualified domain name (e.g., freshlead.dev)"
    echo "  email         (Optional) Email for Let's Encrypt notifications and account recovery"
    echo ""
    echo "Examples:"
    echo "  $0 freshlead.dev"
    echo "  $0 freshlead.dev admin@freshlead.dev"
    exit 1
}

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
if [[ $# -lt 1 ]]; then
    log_error "Domain name is required."
    usage
fi

DOMAIN_NAME="$1"
EMAIL="${2:-}"  # Optional
LE_EMAIL_FLAG=""

if [[ -n "$EMAIL" ]]; then
    LE_EMAIL_FLAG="--email $EMAIL"
else
    LE_EMAIL_FLAG="--register-unsafely-without-email"
fi

log_info "Starting SSL certificate setup for: ${DOMAIN_NAME}"

# ---------------------------------------------------------------------------
# Prerequisites Check
# ---------------------------------------------------------------------------
log_info "Checking prerequisites..."

# Check Docker
if ! command_exists docker; then
    log_error "Docker is not installed. Install it first:"
    echo "  Ubuntu/Debian:  curl -fsSL https://get.docker.com | sh"
    echo "  Or visit:       https://docs.docker.com/engine/install/"
    exit 1
fi
log_success "Docker is installed"

# Check Docker Compose (v2 plugin)
if docker compose version &>/dev/null; then
    COMPOSE_CMD="docker compose"
elif docker-compose version &>/dev/null; then
    COMPOSE_CMD="docker-compose"
else
    log_error "Docker Compose is not installed. Install it first:"
    echo "  Ubuntu/Debian:  sudo apt-get install docker-compose-plugin"
    exit 1
fi
log_success "Docker Compose is installed (${COMPOSE_CMD})"

# Check compose file exists
if [[ ! -f "$COMPOSE_FILE" ]]; then
    log_error "Production compose file not found: ${COMPOSE_FILE}"
    exit 1
fi
log_success "Found compose file: ${COMPOSE_FILE}"

# ---------------------------------------------------------------------------
# Step 1: Generate DH Parameters (for forward secrecy)
# ---------------------------------------------------------------------------
log_info "Step 1/5: Checking Diffie-Hellman parameters..."

DH_PARAMS_FILE="${PROJECT_DIR}/certbot/conf/ssl-dhparams.pem"
mkdir -p "${PROJECT_DIR}/certbot/conf"

if [[ -f "$DH_PARAMS_FILE" ]]; then
    log_success "DH parameters already exist at: ${DH_PARAMS_FILE}"
else
    log_info "Generating 2048-bit DH parameters (this may take a few minutes)..."
    openssl dhparam -out "${DH_PARAMS_FILE}" 2048
    log_success "DH parameters generated successfully"
fi

# ---------------------------------------------------------------------------
# Step 2: Replace domain placeholder in nginx config
# ---------------------------------------------------------------------------
log_info "Step 2/5: Configuring nginx for domain: ${DOMAIN_NAME}..."

NGINX_CONF="${PROJECT_DIR}/nginx/nginx.conf"
if [[ ! -f "$NGINX_CONF" ]]; then
    log_error "nginx.conf not found at: ${NGINX_CONF}"
    exit 1
fi

# Replace domain placeholder with actual domain
sed -i "s/\${DOMAIN_NAME}/${DOMAIN_NAME}/g" "$NGINX_CONF"
log_success "nginx.conf updated with domain: ${DOMAIN_NAME}"

# ---------------------------------------------------------------------------
# Step 3: Start nginx in HTTP-only mode for certbot challenge
# ---------------------------------------------------------------------------
log_info "Step 3/5: Starting nginx for ACME challenge..."

# Create a temporary HTTP-only nginx config for initial certbot challenge
TEMP_NGINX_CONF=$(cat <<'EOF'
server {
    listen 80;
    listen [::]:80;
    server_name _;

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
        try_files $uri =404;
    }

    location / {
        return 200 "Certbot challenge server - please wait...\n";
        add_header Content-Type text/plain;
    }
}
EOF
)

# Save original config
cp "$NGINX_CONF" "${NGINX_CONF}.bak"

# Write temporary config for certbot challenge
cat > "$NGINX_CONF" <<< "$TEMP_NGINX_CONF"

# Ensure certbot webroot directory exists
mkdir -p "${PROJECT_DIR}/certbot/www"

# Start nginx container (if not already running)
cd "$PROJECT_DIR"
$COMPOSE_CMD -f "$COMPOSE_FILE" up -d nginx 2>/dev/null || true

# Wait for nginx to be ready
log_info "Waiting for nginx to start..."
for i in {1..30}; do
    if curl -sf http://localhost/.well-known/acme-challenge/test &>/dev/null || \
       curl -sf http://localhost/ &>/dev/null; then
        log_success "nginx is responding on port 80"
        break
    fi
    if [[ $i -eq 30 ]]; then
        log_error "nginx failed to start within 30 seconds"
        # Restore original config
        mv "${NGINX_CONF}.bak" "$NGINX_CONF"
        exit 1
    fi
    sleep 1
done

# ---------------------------------------------------------------------------
# Step 4: Obtain SSL certificate from Let's Encrypt
# ---------------------------------------------------------------------------
log_info "Step 4/5: Requesting SSL certificate from Let's Encrypt..."

CERT_PATH="/etc/letsencrypt/live/${DOMAIN_NAME}"

# Check if certificate already exists (idempotent)
if $COMPOSE_CMD -f "$COMPOSE_FILE" run --rm --entrypoint "/bin/sh -c" certbot \
    "test -f ${CERT_PATH}/fullchain.pem && test -f ${CERT_PATH}/privkey.pem" 2>/dev/null; then
    log_success "SSL certificate already exists for ${DOMAIN_NAME}"
    log_info "Certificate files found at: ${CERT_PATH}"
else
    log_info "No existing certificate found. Requesting new certificate..."

    # Run certbot with webroot plugin
    $COMPOSE_CMD -f "$COMPOSE_FILE" run --rm --entrypoint "" certbot certbot certonly \
        --webroot \
        --webroot-path /var/www/certbot \
        $LE_EMAIL_FLAG \
        -d "$DOMAIN_NAME" \
        --rsa-key-size 2048 \
        --agree-tos \
        --no-eff-email \
        --force-renewal \
        || {
            log_error "Certbot failed to obtain certificate."
            log_info "Common issues:"
            echo "  1. Domain DNS not pointing to this server"
            echo "  2. Port 80 not open in firewall (check: ufw status / iptables -L)"
            echo "  3. Another service is using port 80"
            echo "  4. Domain name is incorrect"
            echo ""
            # Restore original config on failure
            mv "${NGINX_CONF}.bak" "$NGINX_CONF"
            exit 1
        }

    log_success "SSL certificate obtained successfully for ${DOMAIN_NAME}"
fi

# ---------------------------------------------------------------------------
# Step 5: Restore nginx config with SSL and restart
# ---------------------------------------------------------------------------
log_info "Step 5/5: Activating SSL configuration..."

# Restore original config with SSL
mv "${NGINX_CONF}.bak" "$NGINX_CONF"

# Re-apply domain name (in case it was in the backup)
sed -i "s/\${DOMAIN_NAME}/${DOMAIN_NAME}/g" "$NGINX_CONF"

# Reload nginx to pick up SSL configuration
$COMPOSE_CMD -f "$COMPOSE_FILE" exec nginx nginx -s reload 2>/dev/null || \
    $COMPOSE_CMD -f "$COMPOSE_FILE" restart nginx

log_success "nginx reloaded with SSL configuration"

# ---------------------------------------------------------------------------
# Step 6: Configure Auto-Renewal (Cron)
# ---------------------------------------------------------------------------
log_info "Setting up automatic certificate renewal..."

# Create renewal script
RENEW_SCRIPT="${PROJECT_DIR}/scripts/renew-certs.sh"
cat > "$RENEW_SCRIPT" << EOF
#!/usr/bin/env bash
# =============================================================================
# FreshLead API — SSL Certificate Auto-Renewal
# =============================================================================
# This script is run by cron to automatically renew Let's Encrypt certificates.
# Runs twice daily as recommended by Let's Encrypt.
#
# Cron entry: 0 3,15 * * * ${RENEW_SCRIPT} >> /var/log/freshlead-cert-renewal.log 2>&1
# =============================================================================

set -e

export PATH="/usr/local/bin:/usr/bin:/bin"

LOG_FILE="/var/log/freshlead-cert-renewal.log"
COMPOSE_CMD="${COMPOSE_CMD}"
COMPOSE_FILE="${COMPOSE_FILE}"

echo "[\$(date '+%Y-%m-%d %H:%M:%S')] Starting certificate renewal check..." >> "\$LOG_FILE"

# Run certbot renew
cd "${PROJECT_DIR}"
if \$COMPOSE_CMD -f "\$COMPOSE_FILE" run --rm --entrypoint "" certbot certbot renew >> "\$LOG_FILE" 2>&1; then
    echo "[\$(date '+%Y-%m-%d %H:%M:%S')] Certificate renewal successful. Reloading nginx..." >> "\$LOG_FILE"
    \$COMPOSE_CMD -f "\$COMPOSE_FILE" exec nginx nginx -s reload >> "\$LOG_FILE" 2>&1 || true
    echo "[\$(date '+%Y-%m-%d %H:%M:%S')] Renewal process complete." >> "\$LOG_FILE"
else
    echo "[\$(date '+%Y-%m-%d %H:%M:%S')] Certificate renewal failed or not due." >> "\$LOG_FILE"
fi
EOF

chmod +x "$RENEW_SCRIPT"
log_success "Renewal script created at: ${RENEW_SCRIPT}"

# Add to crontab if not already present
CRON_ENTRY="0 3,15 * * * ${RENEW_SCRIPT} >> /var/log/freshlead-cert-renewal.log 2>&1"

# Ensure log file exists
touch /var/log/freshlead-cert-renewal.log 2>/dev/null || true

# Check if cron job already exists
if crontab -l 2>/dev/null | grep -qF "$RENEW_SCRIPT"; then
    log_info "Cron renewal job already exists — skipping"
else
    # Add to current user's crontab
    (crontab -l 2>/dev/null || echo "") | grep -v "$RENEW_SCRIPT" | { cat; echo "$CRON_ENTRY"; } | crontab -
    log_success "Cron renewal job added: ${CRON_ENTRY}"
fi

# Show current cron jobs for verification
log_info "Current certificate renewal schedule:"
crontab -l 2>/dev/null | grep -F "$RENEW_SCRIPT" || echo "  (none — will be set up by deploy.sh if running as the service user)"

# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
echo ""
echo "========================================"
echo "  SSL Certificate Setup Complete!"
echo "========================================"
echo ""
echo "  Domain:     ${DOMAIN_NAME}"
echo "  Certificate: ${CERT_PATH}/fullchain.pem"
echo "  Private Key: ${CERT_PATH}/privkey.pem"
echo "  DH Params:  ${DH_PARAMS_FILE}"
echo ""
echo "  Auto-renewal: ${RENEW_SCRIPT}"
echo "  Cron schedule: Twice daily at 03:00 and 15:00"
echo ""
echo "  Verify your site:"
echo "    https://${DOMAIN_NAME}"
echo "    https://${DOMAIN_NAME}/api/health"
echo ""
echo "  Test certificate:"
echo "    openssl s_client -connect ${DOMAIN_NAME}:443 -servername ${DOMAIN_NAME} </dev/null"
echo ""
echo "  Test renewal (dry run):"
echo "    ${COMPOSE_CMD} -f ${COMPOSE_FILE} run --rm --entrypoint '' certbot certbot renew --dry-run"
echo ""

log_success "SSL setup complete! Your site should now be accessible via HTTPS."
