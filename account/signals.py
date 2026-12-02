"""Signal receivers. Connected in AccountConfig.ready()."""
from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models.signals import post_save
from django.dispatch import receiver

from .events import password_changed
from .models import Profile
from .services.notifications import send_password_changed_notice
from .services.throttle import client_ip, login_throttle


@receiver(post_save, sender=User, dispatch_uid='account_create_profile')
def create_profile(sender, instance, created, raw=False, **kwargs):
    # Fixtures load rows with raw=True and restore related objects themselves.
    if created and not raw:
        Profile.objects.get_or_create(user=instance)


@receiver(user_login_failed, dispatch_uid='account_count_failed_login')
def count_failed_login(sender, credentials, request=None, **kwargs):
    identifier = (credentials or {}).get('username')
    if identifier:
        login_throttle().hit(identifier, client_ip(request))


@receiver(user_logged_in, dispatch_uid='account_clear_failed_logins')
def clear_failed_logins(sender, request, user, **kwargs):
    identifier = request.POST.get('username') if request is not None else None
    if identifier:
        login_throttle().reset(identifier, client_ip(request))


@receiver(password_changed, dispatch_uid='account_notify_password_changed')
def notify_password_changed(sender, user, reason='change', **kwargs):
    send_password_changed_notice(user, reason=reason)
