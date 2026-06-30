# =============================================================================
# FreshLead API — Production Dockerfile
# =============================================================================
# Multi-stage build for a lean, secure production image.
#   Stage 1: Base + system dependencies + Python packages
#   Stage 2: Production runtime (non-root, minimal layers)
# =============================================================================

# ------------------------------------------------------------------------------
# STAGE 1: Builder
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS builder

# Avoid interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive

# Install system build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment — isolates Python deps from system
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# ------------------------------------------------------------------------------
# STAGE 2: Production Runtime
# ------------------------------------------------------------------------------
FROM python:3.11-slim AS production

# Avoid interactive prompts
ENV DEBIAN_FRONTEND=noninteractive

# Install runtime system dependencies (no build tools)
# curl is kept for the healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN groupadd --gid 1000 freshlead \
    && useradd --uid 1000 --gid freshlead --shell /bin/bash --create-home freshlead

# Set working directory
WORKDIR /app

# Copy application code
COPY --chown=freshlead:freshlead app/ ./app/

# Switch to non-root user
USER freshlead

# Expose API port
EXPOSE 8000

# Health check — FastAPI /health endpoint expected to return 200
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Default: production mode (no --reload)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


# ------------------------------------------------------------------------------
# STAGE 3: Development Target (extends production with --reload)
# ------------------------------------------------------------------------------
FROM production AS development

# Development mode with auto-reload for code changes
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
