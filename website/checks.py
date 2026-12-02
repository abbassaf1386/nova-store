"""Deployment checks that run with ``manage.py check`` (and ``check --deploy`` in CI)."""
from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def https_is_enabled(app_configs, **kwargs):
    problems = []
    if not settings.DEBUG and not settings.HTTPS_ENABLED:
        problems.append(Warning(
            'HTTPS is switched off (DJANGO_HTTPS=0): session and CSRF cookies are not marked Secure.',
            hint='Fine for a local trial over http://localhost. For a public site set DJANGO_HTTPS=1, '
                 'DJANGO_BEHIND_HTTPS_PROXY=1 and serve it through TLS (deploy/nginx.https.conf).',
            id='nova.W001'))
    if settings.HTTPS_ENABLED and not settings.DEBUG and not settings.BEHIND_HTTPS_PROXY:
        problems.append(Warning(
            'DJANGO_HTTPS=1 but DJANGO_BEHIND_HTTPS_PROXY=0: behind nginx every request looks like plain HTTP to Django, '
            'which causes redirect loops. Set DJANGO_BEHIND_HTTPS_PROXY=1 when a trusted proxy terminates TLS.',
            id='nova.W002'))
    return problems
