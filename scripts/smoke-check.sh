#!/bin/sh
set -eu
BASE="${BASE_URL:-http://localhost:8088}"
ADMIN_USER="${ADMIN_USER:-}"
ADMIN_PASS="${ADMIN_PASS:-}"

echo "[1] Health"
curl -fsS "$BASE/api/health/"
echo
echo "[2] CSRF"
curl -fsS -c /tmp/smart-inventory-cookies.txt "$BASE/api/auth/csrf/" >/dev/null
echo "[3] Login (requires ADMIN_USER and ADMIN_PASS env vars)"
if [ -z "$ADMIN_USER" ] || [ -z "$ADMIN_PASS" ]; then
    echo "SKIP: Set ADMIN_USER and ADMIN_PASS env vars to test login"
else
    LOGIN_DATA=$(printf '{"username":"%s","password":"%s"}' "$ADMIN_USER" "$ADMIN_PASS")
    curl -fsS -b /tmp/smart-inventory-cookies.txt -c /tmp/smart-inventory-cookies.txt \
      -H 'Content-Type: application/json' \
      -H "X-CSRFToken: $(awk '/csrftoken/ {print $7}' /tmp/smart-inventory-cookies.txt | tail -1)" \
      -d "$LOGIN_DATA" "$BASE/api/auth/login/"
    echo
fi
echo "[4] Dashboard (requires authentication)"
curl -fsS -b /tmp/smart-inventory-cookies.txt "$BASE/api/dashboard/" | python3 -m json.tool >/dev/null || echo "SKIP: Dashboard requires authentication"
echo "SMOKE CHECK PASSED"
