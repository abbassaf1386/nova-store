"""Container health probe: call /healthz/ on loopback with a Host header Django will accept."""
import os
import sys
import urllib.request

hosts = [h.strip().lstrip('.') for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost').split(',')]
host = next((h for h in hosts if h and h != '*'), 'localhost')
try:
    urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/healthz/', headers={'Host': host}), timeout=4)
except Exception as exc:  # any failure (HTTP error, refused connection, timeout) means unhealthy
    print(exc, file=sys.stderr)
    sys.exit(1)
