#!/bin/sh
set -eu
BASE="${BASE_URL:-http://localhost:8088}"
echo "[1] Health"
curl -fsS "$BASE/api/health/"
echo
echo "[2] CSRF"
curl -fsS -c /tmp/smart-inventory-cookies.txt "$BASE/api/auth/csrf/" >/dev/null
echo "[3] Login"
python3 - <<'PY' >/tmp/smart-inventory-login.json
import json
print(json.dumps({'username':'admin','password':'Admin123!'}))
PY
curl -fsS -b /tmp/smart-inventory-cookies.txt -c /tmp/smart-inventory-cookies.txt \
  -H 'Content-Type: application/json' \
  -H "X-CSRFToken: $(awk '/csrftoken/ {print $7}' /tmp/smart-inventory-cookies.txt | tail -1)" \
  -d @/tmp/smart-inventory-login.json "$BASE/api/auth/login/"
echo
echo "[4] Dashboard"
curl -fsS -b /tmp/smart-inventory-cookies.txt "$BASE/api/dashboard/" | python3 -m json.tool >/dev/null
echo "SMOKE CHECK PASSED"
