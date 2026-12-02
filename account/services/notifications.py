"""Outgoing account notifications. Failures are logged, never raised to the user."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_password_changed_notice(user, reason='change'):
    """Tell the account owner that the password changed (security best practice)."""
    if not user.email:
        return False
    context = {'user': user, 'reason': reason}
    subject = render_to_string('account/email/password_changed_subject.txt', context).strip()
    body = render_to_string('account/email/password_changed.txt', context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])
    except Exception:
        logger.exception('Could not send password-changed notice to user %s', user.pk)
        return False
    return True
