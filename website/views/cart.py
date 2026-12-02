from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..models import Product, ProductVariant
from ..services import build_cart_snapshot
from .common import _positive_int, base_context


def _cart_items(request):
    """Use the same normalized price/inventory snapshot as checkout."""
    items, total, clean_cart = build_cart_snapshot(request.session.get('cart', {}))
    if clean_cart != request.session.get('cart', {}):
        request.session['cart'] = clean_cart
        request.session.modified = True
    return items, total


def _session_cart(request):
    cart = request.session.get('cart', {})
    return cart if isinstance(cart, dict) else {}


def _error(message, status):
    return JsonResponse({'ok': False, 'error': message}, status=status)


def cart_page(request):
    items, total = _cart_items(request)
    return render(request, 'shop/cart.html', base_context(request) | {'cart_items': items, 'cart_total': total})


@require_POST
def cart_add(request, pid):
    product = get_object_or_404(Product, pk=pid, is_active=True)
    variant_id = request.POST.get('variant_id')
    variant = product.variants.filter(pk=variant_id, is_active=True).first() if str(variant_id).isdigit() else None
    if not product.variants.exists():
        return _error('برای این محصول هنوز سایز و رنگ قابل خرید ثبت نشده است.', 409)
    if not variant:
        return _error('لطفاً ترکیب رنگ و سایز معتبر را انتخاب کنید.', 400)
    try:
        requested_qty = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        return _error('تعداد واردشده معتبر نیست.', 400)
    if requested_qty < 1:
        return _error('تعداد باید حداقل یک باشد.', 400)
    if variant.stock < 1:
        return _error('این تنوع در حال حاضر ناموجود است.', 409)
    key = f'{product.id}:{variant.id}'
    cart = _session_cart(request)
    old = cart.get(key, {}) if isinstance(cart.get(key, {}), dict) else {}
    new_qty = min(99, variant.stock, _positive_int(old.get('quantity', 0), 0) + min(requested_qty, 99))
    cart[key] = {'product_id': product.id, 'variant_id': variant.id, 'quantity': new_qty}
    request.session['cart'] = cart
    request.session.modified = True
    count = sum(_positive_int(x.get('quantity', 0), 0) if isinstance(x, dict) else 0 for x in cart.values())
    return JsonResponse({'ok': True, 'count': count, 'quantity': new_qty})


@require_POST
def cart_update(request, key):
    cart = _session_cart(request)
    item = cart.get(key)
    if not isinstance(item, dict):
        return redirect('website:cart')
    try:
        qty = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        qty = 1
    if qty < 1:
        cart.pop(key, None)
    else:
        variant_id, product_id = item.get('variant_id'), item.get('product_id')
        variant = ProductVariant.objects.filter(
            pk=variant_id, product_id=product_id, is_active=True, product__is_active=True,
        ).first() if str(variant_id).isdigit() and str(product_id).isdigit() else None
        if variant is None:
            cart.pop(key, None)
            messages.warning(request, 'یک تنوع از سبد حذف شد چون دیگر معتبر نیست.')
        elif variant.stock < 1:
            cart.pop(key, None)
            messages.warning(request, 'تنوع ناموجود از سبد حذف شد.')
        else:
            item['quantity'] = min(qty, 99, variant.stock)
            cart[key] = item
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('website:cart')


@require_POST
def cart_remove(request, key):
    cart = _session_cart(request)
    cart.pop(key, None)
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('website:cart')
