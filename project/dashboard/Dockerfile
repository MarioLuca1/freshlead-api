# =============================================================================
# FreshLead Dashboard — Production Dockerfile
# =============================================================================
# Multi-stage build:
#   Stage 1: Build the React Vite app with production optimizations
#   Stage 2: Serve the built static files with nginx (alpine)
# =============================================================================

# ------------------------------------------------------------------------------
# STAGE 1: Build
# ------------------------------------------------------------------------------
FROM node:20-alpine AS builder

# Set working directory
WORKDIR /app

# Copy package files first for better layer caching
COPY package.json package-lock.json* ./

# Install dependencies
# Use ci for reproducible builds; fallback to install
RUN npm ci --only=production=false 2>/dev/null || npm install

# Copy source code
COPY . .

# Build-time argument: API base URL for the frontend
ARG VITE_API_BASE_URL=https://localhost/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

# Production build
RUN npm run build

# ------------------------------------------------------------------------------
# STAGE 2: Production Runtime (nginx)
# ------------------------------------------------------------------------------
FROM nginx:1.25-alpine AS production

# Remove default nginx static assets
RUN rm -rf /usr/share/nginx/html/*

# Copy built static files from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy a minimal nginx config for serving the SPA (handles client-side routing)
RUN cat > /etc/nginx/conf.d/default.conf <<'EOF'
server {
    listen 80;
    server_name localhost;
    root /usr/share/nginx/html;
    index index.html;

    # Gzip compression for static assets
    gzip on;
    gzip_vary on;
    gzip_min_length 256;
    gzip_types
        text/plain
        text/css
        text/javascript
        application/javascript
        application/json
        image/svg+xml
        font/woff2;

    # Cache static assets aggressively (they have content hashes in Vite builds)
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot|otf|json)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
        access_log off;
    }

    # Don't cache HTML (so updates are picked up)
    location ~* \.html$ {
        expires -1;
        add_header Cache-Control "no-store, no-cache, must-revalidate";
    }

    # Handle React Router — serve index.html for all non-file routes
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Health check endpoint
    location /health {
        access_log off;
        return 200 "healthy\n";
        add_header Content-Type text/plain;
    }
}
EOF

# Add security headers to main nginx config
RUN sed -i 's/http {/http {\n    server_tokens off;\n    add_header X-Frame-Options "SAMEORIGIN" always;\n    add_header X-Content-Type-Options "nosniff" always;\n    add_header X-XSS-Protection "1; mode=block" always;\n    add_header Referrer-Policy "strict-origin-when-cross-origin" always;\n/' /etc/nginx/nginx.conf

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget --quiet --tries=1 --spider http://localhost/ || exit 1
