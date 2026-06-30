# =============================================================================
# FreshLead API — Nginx Reverse Proxy + Dashboard (Production)
# =============================================================================
# Multi-stage build:
#   Stage 1: Build React dashboard
#   Stage 2: Production nginx with dashboard static files + reverse proxy config
# =============================================================================

# ------------------------------------------------------------------------------
# STAGE 1: Build React Dashboard
# ------------------------------------------------------------------------------
FROM node:20-alpine AS dashboard-builder

WORKDIR /app

# Copy package files for layer caching
COPY dashboard/package.json dashboard/package-lock.json* ./

# Install dependencies
RUN npm ci --only=production=false 2>/dev/null || npm install

# Copy dashboard source
COPY dashboard/ ./

# Build-time arg for API URL
ARG VITE_API_BASE_URL=https://localhost/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

# Production build
RUN npm run build

# ------------------------------------------------------------------------------
# STAGE 2: Production Nginx
# ------------------------------------------------------------------------------
FROM nginx:1.25-alpine

# Install envsubst for runtime config
RUN apk add --no-cache gettext

# Remove default nginx config
RUN rm -rf /etc/nginx/conf.d/default.conf /usr/share/nginx/html/*

# Copy dashboard static files from builder
COPY --from=dashboard-builder /app/dist /usr/share/nginx/html

# Copy nginx configuration template
COPY nginx/nginx.conf /etc/nginx/nginx.conf.template

# Copy entrypoint script
RUN cat > /docker-entrypoint.sh <<'ENTRYEOF'
#!/bin/sh
# =============================================================================
# Nginx Entrypoint — Substitutes environment variables and starts nginx
# =============================================================================

# Replace environment variables in nginx config template
# DOMAIN_NAME is set via docker-compose.prod.yml from .env
envsubst '$DOMAIN_NAME' < /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf

# Validate nginx config
nginx -t || { echo "Nginx config test failed"; exit 1; }

# Start nginx in foreground
echo "Starting nginx with domain: ${DOMAIN_NAME:-default}"
exec nginx -g 'daemon off;'
ENTRYEOF

RUN chmod +x /docker-entrypoint.sh

# Add security hardening
RUN sed -i 's/server_tokens on/server_tokens off/' /etc/nginx/nginx.conf 2>/dev/null || true

EXPOSE 80 443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget --quiet --tries=1 --spider http://localhost/health || exit 1

ENTRYPOINT ["/docker-entrypoint.sh"]
