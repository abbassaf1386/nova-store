"""Back-in-stock notifications.

A customer taps "اطلاع بده" on a sold-out colour/size -> a ``RestockNotification`` (active)
is stored.  As soon as that variant has stock again, ``dispatch_restock_notifications``
writes a message into the customer's own notification panel and closes the request, so the
customer is told exactly once.  It is called automatically (signals on variant save, stock
release on cancel) and can also be triggered from the operations centre or the
``dispatch_restock_notifications`` management command.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from ..models import Notification, RestockNotification

logger = logging.getLogger(__name__)


def pending_requests(variant_ids=None):
    """Active requests whose variant can be bought right now (stock > 0, variant and product active)."""
    qs = RestockNotification.objects.filter(
        active=True, variant__stock__gt=0, variant__is_active=True, variant__product__is_active=True,
    ).select_related('user', 'variant', 'variant__product')
    if variant_ids is not None:
        qs = qs.filter(variant_id__in=list(variant_ids))
    return qs


def _message_for(variant):
    product = variant.product
    title = f'«{product.name}» موجود شد'
    body = (f'کالای مورد انتظار شما اضافه شد: رنگ {variant.color}، سایز {variant.size} '
            f'اکنون در فروشگاه موجود است و می‌توانید آن را به سبد خرید اضافه کنید.')
    return title, body


def dispatch_restock_notifications(variant_ids=None):
    """Notify every waiting customer whose variant is back in stock. Returns the number notified.

    Safe to call repeatedly: each request is closed with a conditional UPDATE inside the same
    transaction that creates the notification, so two concurrent callers can never notify twice.
    """
    notified = 0
    now = timezone.now()
    for request_row in pending_requests(variant_ids):
        variant = request_row.variant
        title, body = _message_for(variant)
        with transaction.atomic():
            closed = RestockNotification.objects.filter(pk=request_row.pk, active=True).update(active=False, notified_at=now)
            if not closed:
                continue
            Notification.objects.create(
                user=request_row.user, kind=Notification.KIND_RESTOCK, title=title, body=body,
                url=reverse('website:product', args=[variant.product_id]), variant=variant,
            )
        notified += 1
        _send_email_best_effort(request_row.user, title, body)
    return notified


def _send_email_best_effort(user, title, body):
    """Extra channel only when a real mail server is configured; never blocks or fails the panel message."""
    if not getattr(settings, 'EMAIL_HOST', '') or not user.email:
        return
    try:
        send_mail(title, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception:  # pragma: no cover - mail problems must never break stock updates
        logger.exception('Restock e-mail failed for user %s', user.pk)
