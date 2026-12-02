"""Customers ask to be told when a sold-out size is back in stock."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from ..models import ProductVariant, RestockNotification


@login_required
@require_POST
def request_restock(request, variant_id):
    variant = get_object_or_404(ProductVariant.objects.select_related('product'), pk=variant_id, is_active=True, product__is_active=True)
    if variant.stock > 0:
        messages.info(request, 'این ترکیب در حال حاضر موجود است؛ می‌توانید آن را انتخاب کنید.')
    else:
        _, created = RestockNotification.objects.get_or_create(user=request.user, variant=variant, active=True)
        messages.success(request, 'درخواست اطلاع‌رسانی ثبت شد.' if created else 'درخواست فعال قبلی شما از قبل ثبت شده است.')
    return redirect('website:product', pid=variant.product_id)
