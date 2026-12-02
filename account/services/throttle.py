"""Cache-backed attempt limiter used for failed logins and reset requests."""
import hashlib
import ipaddress

from django.conf import settings
from django.core.cache import cache as default_cache

from .identity import looks_like_phone, normalize_phone


def client_ip(request):
    """Return the caller's IP address.

    Behind a reverse proxy ``REMOTE_ADDR`` is the proxy itself, so every visitor would share one
    throttle bucket. ``NOVA_TRUSTED_PROXY_COUNT`` is the number of proxies we control (nginx = 1):
    the address that the outermost trusted proxy saw is the Nth entry from the END of
    ``X-Forwarded-For``. Entries further left are client-supplied and are never trusted.
    """
    if request is None:
        return ''
    remote = request.META.get('REMOTE_ADDR', '')
    hops = int(getattr(settings, 'NOVA_TRUSTED_PROXY_COUNT', 0) or 0)
    if hops <= 0:
        return remote
    forwarded = [part.strip() for part in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if part.strip()]
    if len(forwarded) >= hops:
        try:
            return str(ipaddress.ip_address(forwarded[-hops]))
        except ValueError:
            pass
    return remote


class AttemptThrottle:
    """Counts attempts per (identifier, IP) inside a fixed window.

    The cache is injected so tests and alternative stores (Redis) need no code change.
    """

    def __init__(self, scope, max_attempts, window_seconds, cache=None):
        self.scope = scope
        self.max_attempts = max_attempts
        self.window = window_seconds
        self.cache = cache or default_cache

    def _key(self, identifier, ip):
        text = (identifier or '').strip()
        canonical = normalize_phone(text) if looks_like_phone(text) else text.lower()
        digest = hashlib.sha256(f'{canonical}|{ip}'.encode('utf-8')).hexdigest()
        return f'throttle:{self.scope}:{digest}'

    def is_blocked(self, identifier, ip=''):
        return (self.cache.get(self._key(identifier, ip)) or 0) >= self.max_attempts

    def hit(self, identifier, ip=''):
        key = self._key(identifier, ip)
        if self.cache.add(key, 1, self.window):
            return 1
        try:
            return self.cache.incr(key)
        except ValueError:  # key expired between add() and incr()
            self.cache.set(key, 1, self.window)
            return 1

    def reset(self, identifier, ip=''):
        self.cache.delete(self._key(identifier, ip))


def login_throttle():
    return AttemptThrottle('login', getattr(settings, 'LOGIN_MAX_ATTEMPTS', 5),
                           getattr(settings, 'LOGIN_LOCK_SECONDS', 900))


def reset_throttle():
    return AttemptThrottle('reset', getattr(settings, 'PASSWORD_RESET_MAX_REQUESTS', 5),
                           getattr(settings, 'PASSWORD_RESET_WINDOW_SECONDS', 3600))
