"""Order lifecycle: the ONE place that decides how an order may change state.

Why a service?  Before, the admin, the owner dashboard and the expire command each had
their own copy of "restore stock when cancelled". One copy was missing (the dashboard),
so cancelling there silently lost inventory. Now every caller goes through change_state().

State machine (arrows are the only allowed status moves):

    pending ──> processing ──> shipped ──> delivered
       │             │
       └─────────────┴──> cancelled          (delivered and cancelled are final)
"""
from django.db import transaction
from django.db.models import F, Sum

from ..models import Order, Product, ProductVariant

ALLOWED_TRANSITIONS = {
    'pending': {'processing', 'cancelled'},
    'processing': {'shipped', 'cancelled'},
    'shipped': {'delivered'},
    'delivered': set(),
    'cancelled': set(),
}


class InvalidTransition(Exception):
    """Raised with a human-readable (Persian) reason when a change is not allowed."""


def _status_label(value):
    return dict(Order.STATUS_CHOICES).get(value, value)


def _lines(order):
    """Yield (product_id, variant_id, quantity) for every line of an order."""
    for item in order.items.all():
        yield item.product_id, item.variant_id, item.quantity


def _release_stock(order):
    released_variants = []
    for _product_id, variant_id, quantity in _lines(order):
        if variant_id:
            ProductVariant.objects.filter(pk=variant_id).update(stock=F('stock') + quantity)
            released_variants.append(variant_id)
    if released_variants:
        # queryset.update() sends no signals, so tell waiting customers explicitly (after commit).
        from .restock import dispatch_restock_notifications
        transaction.on_commit(lambda: dispatch_restock_notifications(released_variants))


def _adjust_sales(order, direction):
    for product_id, _variant_id, quantity in _lines(order):
        if not product_id:
            continue
        products = Product.objects.filter(pk=product_id)
        if direction > 0:
            products.update(sales_count=F('sales_count') + quantity)
        else:
            products.filter(sales_count__gte=quantity).update(sales_count=F('sales_count') - quantity)


def _counts_as_sale(status, payment_status):
    return payment_status == 'paid' and status != 'cancelled'


@transaction.atomic
def change_state(order, *, status=None, payment_status=None):
    """Move an order to a new status and/or payment status, with all side effects.

    Locks the row first, so two staff members clicking at once cannot both release the
    same stock. Returns the fresh, saved order. Raises InvalidTransition for illegal moves.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    new_status = status or order.status
    new_payment = payment_status or order.payment_status

    if new_status not in dict(Order.STATUS_CHOICES):
        raise InvalidTransition('وضعیت سفارش معتبر نیست.')
    if new_payment not in dict(Order.PAYMENT_CHOICES):
        raise InvalidTransition('وضعیت پرداخت معتبر نیست.')
    if new_status != order.status and new_status not in ALLOWED_TRANSITIONS[order.status]:
        raise InvalidTransition(
            f'تغییر وضعیت از «{_status_label(order.status)}» به «{_status_label(new_status)}» مجاز نیست.')
    if order.status == 'cancelled' and new_payment != order.payment_status:
        raise InvalidTransition('پرداخت سفارش لغوشده قابل تغییر نیست.')
    if order.return_requests.filter(status='refunded').exists() and new_payment != 'refunded':
        raise InvalidTransition('وضعیت پرداخت سفارش بازپرداخت‌شده قابل تغییر نیست.')

    if new_status == 'cancelled' and order.status != 'cancelled' and order.payments.filter(status='verifying').exists():
        raise InvalidTransition('پرداخت این سفارش هم‌اکنون در حال تأیید توسط درگاه است؛ چند دقیقه بعد دوباره تلاش کنید.')

    was_sale = _counts_as_sale(order.status, order.payment_status)
    is_sale = _counts_as_sale(new_status, new_payment)
    cancelling = new_status == 'cancelled' and order.status != 'cancelled'

    if cancelling:
        _release_stock(order)
    if is_sale and not was_sale:
        _adjust_sales(order, +1)
    elif was_sale and not is_sale:
        _adjust_sales(order, -1)

    order.status, order.payment_status = new_status, new_payment
    order.save(update_fields=['status', 'payment_status'])
    if order.user_id and is_sale and not was_sale:
        from ..models import LoyaltyTransaction
        points = int(order.subtotal // 100000)  # one point per 100,000 Toman paid
        if points > 0:
            LoyaltyTransaction.objects.create(
                order=order, transaction_type='earn', user_id=order.user_id,
                points=points, description=f'امتیاز سفارش شماره {order.id}'
            )
    elif order.user_id and was_sale and not is_sale:
        from ..models import LoyaltyTransaction
        balance = LoyaltyTransaction.objects.filter(order=order).aggregate(
            total=Sum('points')
        )['total'] or 0
        if balance > 0:
            LoyaltyTransaction.objects.create(
                order=order, transaction_type='reversal', user_id=order.user_id,
                points=-balance, description=f'برگشت امتیاز سفارش شماره {order.id}'
            )
    return order


def expire_unpaid(order):
    """Cancel one stale unpaid order (used by the expire_unpaid_orders command)."""
    return change_state(order, status='cancelled')
