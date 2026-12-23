#!/bin/sh
set -e

# Render sets RENDER_EXTERNAL_URL to the public HTTPS URL of the service.
# The frontend is served from the same origin, so browser non-GET requests
# send this Origin header. The API checks it against CORS_ORIGINS.
# Set CORS_ORIGINS yourself (JSON list) to add custom domains.
if [ -n "$RENDER_EXTERNAL_URL" ] && [ -z "$CORS_ORIGINS" ]; then
  export CORS_ORIGINS="[\"$RENDER_EXTERNAL_URL\"]"
fi

# Apply migrations and seed the standard categories before serving traffic.
alembic upgrade head
python -m app.seed

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
