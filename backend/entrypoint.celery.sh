#!/bin/sh
set -e

# Wait for backend to complete migrations by polling the health endpoint
HEALTH_URL="${HEALTH_URL:-http://backend:8000/api/health/}"
echo "Waiting for backend to be ready at $HEALTH_URL..."
for i in $(seq 1 60); do
    if python -c "import urllib.request; urllib.request.urlopen('$HEALTH_URL', timeout=3)" 2>/dev/null; then
        echo "Backend is healthy."
        break
    fi
    echo "Waiting... ($i/60)"
    sleep 5
done

exec "$@"
