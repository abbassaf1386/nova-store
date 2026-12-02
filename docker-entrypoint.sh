#!/bin/sh
set -eu
mkdir -p "${DJANGO_MEDIA_ROOT:-/data/media}"
if [ "${DJANGO_HTTPS:-1}" = "0" ] && [ "${DJANGO_DEBUG:-0}" = "0" ]; then
  echo "WARNING: DJANGO_HTTPS=0 -> plain-HTTP TRIAL mode. Cookies are not marked Secure. Do not expose this publicly." >&2
fi
python manage.py migrate --noinput
python manage.py collectstatic --noinput
# --worker-tmp-dir: Gunicorn heartbeat files in RAM (a slow/overlay disk can make workers look hung in containers).
exec gunicorn project.wsgi:application --bind 0.0.0.0:8000 --workers "${WEB_CONCURRENCY:-3}" \
  --timeout 60 --graceful-timeout 30 --worker-tmp-dir /dev/shm --access-logfile - --error-logfile -
