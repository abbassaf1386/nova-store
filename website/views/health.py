from django.db import connection
from django.http import JsonResponse


def healthz(request):
    """Minimal deployment health endpoint; never exposes secrets or database details."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({'status': 'unhealthy'}, status=503)
    return JsonResponse({'status': 'ok', 'service': 'nova-store'})
