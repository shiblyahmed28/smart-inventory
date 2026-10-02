# QA Shell Script Library

## smoke_test.sh — Quick smoke test

```bash
#!/bin/bash
# Quick smoke test: verify application is running and core functions work
set -e

BASE_URL="http://localhost:8088"
PASS=0
FAIL=0

# 1. Frontend loads
if curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/" | grep -q "200"; then
    echo "PASS: Frontend loads"
    ((PASS++))
else
    echo "FAIL: Frontend does not load"
    ((FAIL++))
fi

# 2. Backend health check
if curl -s "$BASE_URL/api/health/" | grep -q "ok"; then
    echo "PASS: Backend health check"
    ((PASS++))
else
    echo "FAIL: Backend health check failed"
    ((FAIL++))
fi

# 3. Login works
LOGIN_RESP=$(curl -s -c /tmp/smoke_cookies.txt -X POST "$BASE_URL/api/auth/login/" \
    -H "Content-Type: application/json" \
    -d '{"username":"admin","password":"Admin123!"}' 2>/dev/null || echo "")
if echo "$LOGIN_RESP" | grep -q "admin"; then
    echo "PASS: Login successful"
    ((PASS++))
else
    echo "FAIL: Login failed"
    ((FAIL++))
fi

# 4. CSRF token retrieval
CSRF_RESP=$(curl -s -b /tmp/smoke_cookies.txt "$BASE_URL/api/auth/csrf/" 2>/dev/null || echo "")
if echo "$CSRF_RESP" | grep -q "csrfToken"; then
    echo "PASS: CSRF token retrieved"
    ((PASS++))
else
    echo "FAIL: CSRF token not retrieved"
    ((FAIL++))
fi

# 5. Dashboard API accessible
DASH_RESP=$(curl -s -b /tmp/smoke_cookies.txt "$BASE_URL/api/dashboard/" 2>/dev/null || echo "")
if echo "$DASH_RESP" | grep -q "total_quantity"; then
    echo "PASS: Dashboard accessible"
    ((PASS++))
else
    echo "FAIL: Dashboard not accessible"
    ((FAIL++))
fi

# Summary
echo ""
echo "=== Smoke Test Summary ==="
echo "Passed: $PASS"
echo "Failed: $FAIL"

if [ $FAIL -gt 0 ]; then
    exit 1
fi
```

## auth_test.sh — Authentication and authorization tests

```bash
#!/bin/bash
# Authentication and authorization tests
BASE_URL="http://localhost:8088"

# Test unauthenticated access
echo "=== Test: Unauthenticated API access ==="
RESP=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/users/")
if [ "$RESP" = "403" ]; then
    echo "PASS: Unauthenticated access blocked (403)"
else
    echo "FAIL: Expected 403, got $RESP"
fi

# Test login rate limiting
echo "=== Test: Login rate limiting ==="
for i in $(seq 1 12); do
    CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_URL/api/auth/login/" \
        -H "Content-Type: application/json" \
        -d "{\"username\":\"admin\",\"password\":\"wrong$i\"}")
    echo "  Attempt $i: $CODE"
done

# Test user can only see own login history
echo "=== Test: Login history scope ==="
# (requires separate low-privilege user session)
echo "  Manual test: login as incharge, check /api/login-history/ only shows own sessions"
```

## security_scan.sh — Basic security checks

```bash
#!/bin/bash
# Basic security checks
BASE_URL="http://localhost:8088"

echo "=== Security Headers Check ==="
curl -s -D - -o /dev/null "$BASE_URL/" | grep -i \
    "content-security-policy\|strict-transport-security\|x-frame-options\|x-content-type-options\|referrer-policy" \
    | while read line; do echo "  $line"; done

echo ""
echo "=== DEBUG Mode Check ==="
docker compose exec -T backend python -c "import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); import django; django.setup(); from django.conf import settings; print(f'DEBUG = {settings.DEBUG}')" 2>/dev/null

echo ""
echo "=== SECRET_KEY Check ==="
docker compose exec -T backend python -c "import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); import django; django.setup(); from django.conf import settings; print(f'SECRET_KEY = {settings.SECRET_KEY[:20]}... (length={len(settings.SECRET_KEY)})')" 2>/dev/null

echo ""
echo "=== Cookie Security Flags ==="
curl -s -D - -o /dev/null -X POST "$BASE_URL/api/auth/login/" \
    -H "Content-Type: application/json" \
    -d '{"username":"admin","password":"Admin123!"}' 2>/dev/null | grep -i "set-cookie" | while read line; do echo "  $line"; done

echo ""
echo "=== Public Endpoints Check ==="
echo -n "  Barcode: "; curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/barcode/test/"
echo -n "  QR: "; curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/qr/test/"
echo -n "  Health: "; curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/health/"
```
