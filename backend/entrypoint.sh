#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py collectstatic --noinput >/dev/null 2>&1 || true
exec "$@"
