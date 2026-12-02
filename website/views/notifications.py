"""Customer notification panel: messages (e.g. "back in stock") and waiting restock requests."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..models import Notification, RestockNotification
from .common import base_context


@login_required
def notification_list(request):
    notes = Notification.objects.filter(user=request.user).select_related('variant', 'variant__product')
    page_obj = Paginator(notes, 15).get_page(request.GET.get('page'))
    waiting = RestockNotification.objects.filter(user=request.user, active=True).select_related('variant', 'variant__product').order_by('-created_at')
    return render(request, 'shop/notifications.html', base_context(request) | {
        'page_obj': page_obj, 'notifications': page_obj.object_list, 'waiting_requests': waiting,
    })


@login_required
@require_POST
def notification_mark_read(request, notification_id):
    note = get_object_or_404(Notification, pk=notification_id, user=request.user)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=['is_read'])
    return redirect(note.url or 'website:notifications')


@login_required
@require_POST
def notification_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'همه اعلان‌ها خوانده شد.')
    return redirect('website:notifications')


@login_required
@require_POST
def restock_cancel(request, request_id):
    row = get_object_or_404(RestockNotification, pk=request_id, user=request.user, active=True)
    row.active = False
    row.save(update_fields=['active'])
    messages.info(request, 'درخواست اطلاع‌رسانی لغو شد.')
    return redirect('website:notifications')
