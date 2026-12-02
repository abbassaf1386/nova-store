from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..forms import CheckoutForm, OrderForm
from ..iran_geo import PROVINCE_CITIES
from ..models import LoyaltyTransaction, Order, Product, ReturnRequest, ShippingRate
from ..services import (QUICK_ORDER_TOKEN_SESSION_KEY, CheckoutError, consume_checkout_token, is_payable,
                        issue_checkout_token, place_order, shipping_cost_for)
from .cart import _cart_items
from .common import base_context

ORDER_PLACED_MESSAGE = 'سفارش #{id} ثبت شد. مبلغ نهایی: {total:,.0f} تومان. برای نهایی‌شدن، پرداخت را از همین صفحه انجام بده.'


def add_to_cart_form(request, pid):
    product = get_object_or_404(Product, pk=pid, is_active=True)
    variant_id = request.GET.get('variant')
    variant_id = variant_id if variant_id and variant_id.isdigit() else None
    variant = product.variants.filter(pk=variant_id, is_active=True).first() if variant_id else None
    variants = product.variants.filter(is_active=True, stock__gt=0).order_by('color', 'size')
    has_any_variants = product.variants.filter(is_active=True).exists()
    stock_available = variants.exists() if has_any_variants else False
    form = OrderForm(initial={'customer_name': request.user.get_full_name() or request.user.username} if request.user.is_authenticated else {})
    return render(request, 'shop/quick_order.html', base_context(request) | {
        'product': product, 'variant': variant, 'variants': variants,
        'has_any_variants': has_any_variants, 'stock_available': stock_available, 'form': form,
        'quick_order_token': issue_checkout_token(request.session, QUICK_ORDER_TOKEN_SESSION_KEY),
    })


@login_required
@require_POST
def confirm_order(request, pid):
    """Compatibility quick-order endpoint, routed through the same order service."""
    product = get_object_or_404(Product, pk=pid, is_active=True)
    variant_id = request.POST.get('variant_id')
    variant_id = variant_id if variant_id and variant_id.isdigit() else None
    variant = product.variants.filter(pk=variant_id, is_active=True).first() if variant_id else None
    if not product.variants.exists():
        messages.error(request, 'برای این محصول هنوز سایز و رنگ ثبت نشده است؛ امکان سفارش موقتاً غیرفعال است.')
        return redirect('website:product', pid=pid)
    if variant is None:
        messages.error(request, 'لطفاً رنگ و سایز معتبر محصول را انتخاب کنید.')
        return redirect('website:add_to_cart_form', pid=pid)
    form = OrderForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'اطلاعات سفارش را بررسی و دوباره ارسال کنید.')
        return redirect('website:add_to_cart_form', pid=pid)
    if not consume_checkout_token(request.session, request.POST.get('order_token'), QUICK_ORDER_TOKEN_SESSION_KEY):
        # Double click, refresh or back-button resubmit: the first submit already created the order.
        messages.info(request, 'این سفارش قبلاً ثبت شده است. وضعیت آن را در «سفارش‌های من» ببین.')
        return redirect('website:order_list')
    quantity = form.cleaned_data['quantity']
    cart_key = f'{product.id}:{variant.id if variant else 0}'
    try:
        order = place_order(
            user=request.user,
            cart={cart_key: {'product_id': product.id, 'variant_id': variant.id if variant else None, 'quantity': quantity}},
            customer_name=form.cleaned_data['customer_name'],
            phone_number=form.cleaned_data['phone_number'],
            shipping_address=form.cleaned_data['shipping_address'],
        )
    except CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect('website:add_to_cart_form', pid=pid)
    messages.success(request, ORDER_PLACED_MESSAGE.format(id=order.id, total=order.total_amount))
    return redirect('website:order_list')


@login_required
def order_list(request):
    orders = (Order.objects.filter(user=request.user)
              .prefetch_related('items__product', 'items__variant', 'return_requests')
              .order_by('-ordered_at', '-id'))
    for order in orders:
        order.can_pay = is_payable(order)
        order.can_request_return = (order.status == 'delivered' and order.payment_status == 'paid' and not any(r.status in {'pending', 'approved', 'refunded'} for r in order.return_requests.all()))
    return render(request, 'shop/order_list.html', base_context(request) | {'orders': orders})


@login_required
def checkout(request):
    items, subtotal = _cart_items(request)
    if not items:
        messages.info(request, 'سبد خرید خالی است یا محصولات انتخابی دیگر موجود نیستند.')
        return redirect('website:cart')
    form = CheckoutForm(request.POST or None, initial={
        'customer_name': request.user.get_full_name() or request.user.username,
    })
    form.fields['shipping_province'].required = True
    form.fields['shipping_city'].required = True
    shipping_cost = shipping_cost_for(subtotal, form.data.get('shipping_city', form.initial.get('shipping_city', '')))
    if request.method == 'POST' and form.is_valid():
        if not consume_checkout_token(request.session, request.POST.get('checkout_token')):
            # Double click, refresh or back-button resubmit: the first submit already created the order.
            messages.info(request, 'این سفارش قبلاً ثبت شده است. وضعیت آن را در «سفارش‌های من» ببین.')
            return redirect('website:order_list')
        try:
            order = place_order(
                user=request.user,
                cart=request.session.get('cart', {}),
                customer_name=form.cleaned_data['customer_name'],
                phone_number=form.cleaned_data['phone_number'],
                shipping_address=f"استان {form.cleaned_data['shipping_province']}، {form.cleaned_data['shipping_address']}",
                shipping_city=form.cleaned_data['shipping_city'],
            )
        except CheckoutError as exc:
            messages.error(request, str(exc))
            return redirect('website:cart')
        request.session['cart'] = {}
        request.session.modified = True
        messages.success(request, ORDER_PLACED_MESSAGE.format(id=order.id, total=order.total_amount))
        return redirect('website:order_list')
    return render(request, 'shop/checkout.html', base_context(request) | {
        'form': form, 'cart_items': items, 'cart_subtotal': subtotal, 'iran_geo': PROVINCE_CITIES,
        'shipping_cost': shipping_cost, 'checkout_total': subtotal + shipping_cost,
        'shipping_rates': ([{'city': key, 'fee': value} for key, value in getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {}).items() if key not in {'near', 'far'}] + list(ShippingRate.objects.filter(is_active=True).values('city', 'fee'))),
        'shipping_near_fee': getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {}).get('near', getattr(settings, 'NOVA_SHIPPING_NEAR_FEE', 45000)),
        'shipping_far_fee': getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {}).get('far', getattr(settings, 'NOVA_SHIPPING_FAR_FEE', 55000)),
        'shipping_free_threshold': getattr(settings, 'NOVA_FREE_SHIPPING_THRESHOLD', 0),
        'shipping_near_cities': sorted(getattr(settings, 'NOVA_NEAR_CITIES', ())),
        'checkout_token': request.session.get('checkout_token') or issue_checkout_token(request.session),
    })


@login_required
def loyalty_page(request):
    transactions = LoyaltyTransaction.objects.filter(user=request.user)
    points = transactions.aggregate(total=Sum('points'))['total'] or 0
    tier = 'طلایی' if points >= 100 else ('نقره‌ای' if points >= 40 else 'برنزی')
    return render(request, 'shop/loyalty.html', base_context(request) | {'loyalty_points': points, 'loyalty_tier': tier, 'loyalty_transactions': transactions[:30]})


@login_required
def invoice(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related('items', 'payments'), pk=order_id, user=request.user)
    return render(request, 'shop/invoice.html', base_context(request) | {'order': order})


@login_required
@require_POST
@transaction.atomic
def request_return(request, order_id):
    order = get_object_or_404(Order.objects.select_for_update(), pk=order_id, user=request.user)
    if order.status != 'delivered' or order.payment_status != 'paid':
        messages.error(request, 'درخواست مرجوعی فقط برای سفارش پرداخت‌شده و تحویل‌شده قابل ثبت است.')
        return redirect('website:order_list')
    reason = (request.POST.get('reason') or '').strip()[:1500]
    if len(reason) < 10:
        messages.error(request, 'لطفاً دلیل مرجوعی را حداقل در ۱۰ نویسه توضیح بده.')
        return redirect('website:order_list')
    if order.return_requests.filter(status__in=['pending', 'approved', 'refunded']).exists():
        messages.info(request, 'برای این سفارش قبلاً درخواست مرجوعی ثبت یا نهایی شده است.')
    else:
        ReturnRequest.objects.create(order=order, user=request.user, reason=reason)
        messages.success(request, 'درخواست مرجوعی ثبت شد و در پنل مدیریت بررسی می‌شود.')
    return redirect('website:order_list')
