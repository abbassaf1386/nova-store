"""Validated return/refund workflow. A NOVA return request represents the whole order."""
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ..models import Order, ProductVariant, ReturnRequest


class ReturnWorkflowError(Exception):
    pass


@transaction.atomic
def update_return_request(return_id, *, status, refund_amount=None, admin_note=''):
    request = ReturnRequest.objects.select_for_update().select_related('order').get(pk=return_id)
    order = Order.objects.select_for_update().get(pk=request.order_id)
    allowed = {'pending': {'approved', 'rejected'}, 'approved': {'refunded'},
               'rejected': set(), 'refunded': set()}
    if status != request.status and status not in allowed.get(request.status, set()):
        raise ReturnWorkflowError('تغییر وضعیت مرجوعی مجاز نیست.')
    if status == 'refunded' and request.status == 'refunded':
        raise ReturnWorkflowError('این مرجوعی قبلاً بازپرداخت شده است.')
    if refund_amount is not None:
        draft_amount = Decimal(str(refund_amount))
        if draft_amount < 0 or draft_amount > order.total_amount:
            raise ReturnWorkflowError('مبلغ بازپرداخت باید بین صفر و مبلغ نهایی سفارش باشد.')
        request.refund_amount = draft_amount

    if status == 'refunded' and request.status != 'refunded':
        if order.payment_status != 'paid' or order.status != 'delivered':
            raise ReturnWorkflowError('فقط سفارش پرداخت‌شده و تحویل‌شده قابل بازپرداخت است.')
        amount = Decimal(str(refund_amount if refund_amount is not None else request.refund_amount))
        # This request returns the complete order. Partial-item returns need item-level return lines.
        if amount != order.total_amount:
            raise ReturnWorkflowError('در این نسخه مرجوعی برای کل سفارش است؛ مبلغ بازپرداخت باید برابر مبلغ نهایی سفارش باشد.')
        if request.inventory_restocked or order.return_requests.filter(
            status='refunded', inventory_restocked=True
        ).exclude(pk=request.pk).exists():
            raise ReturnWorkflowError('برای این سفارش قبلاً مرجوعی نهایی و موجودی به انبار برگشته است.')

        variant_ids = []
        for line in order.items.all():
            if line.variant_id:
                ProductVariant.objects.filter(pk=line.variant_id).update(stock=F('stock') + line.quantity)
                variant_ids.append(line.variant_id)

        request.refund_amount = amount
        request.inventory_restocked = True
        request.processed_at = timezone.now()
        request.status = 'refunded'
        request.admin_note = admin_note or request.admin_note
        request.save(update_fields=['refund_amount', 'inventory_restocked', 'processed_at', 'status', 'admin_note'])

        # Mark payment refunded through the shared lifecycle so sales counters and
        # the loyalty ledger are reversed exactly once.
        from .lifecycle import change_state
        change_state(order, payment_status='refunded')
        if variant_ids:
            from .restock import dispatch_restock_notifications
            transaction.on_commit(lambda ids=variant_ids: dispatch_restock_notifications(ids))
        return request

    request.status = status
    request.admin_note = admin_note or request.admin_note
    if status in {'approved', 'rejected'}:
        request.processed_at = timezone.now()
    request.save(update_fields=['status', 'admin_note', 'processed_at', 'refund_amount'])
    return request
