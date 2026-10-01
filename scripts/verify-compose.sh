#!/bin/sh
set -eu
docker compose config >/dev/null
docker compose ps
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py test
./scripts/smoke-check.sh
echo "COMPOSE VERIFICATION PASSED"
