#!/usr/bin/env bash
# =============================================================================
# FreshLead API — Secret Key Generator
# =============================================================================
# Generates a cryptographically secure 64-character hex string suitable
# for use as SECRET_KEY in production environments.
# =============================================================================

set -euo pipefail

# Generate 32 random bytes (256 bits) and encode as 64-char hex
SECRET_KEY=$(openssl rand -hex 32 2>/dev/null || head -c 32 /dev/urandom | xxd -p -c 64)

echo ""
echo "Your FreshLead API SECRET_KEY:"
echo "================================"
echo ""
echo "  ${SECRET_KEY}"
echo ""
echo "================================"
echo ""
echo "Add this to your .env file:"
echo ""
echo "  SECRET_KEY=${SECRET_KEY}"
echo ""
