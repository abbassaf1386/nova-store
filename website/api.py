"""Small JSON REST API (v1) on top of the same services the HTML views use.

Endpoints
---------
GET  /website/api/v1/products/              paginated catalog with filters
GET  /website/api/v1/products/<id>/         product detail with variants
GET  /website/api/v1/orders/                the signed-in user's orders
POST /website/api/v1/orders/                create an order (JSON body)
GET  /website/api/v1/orders/<id>/           one of the signed-in user's orders
POST /website/api/v1/orders/<id>/payment/   start an online payment; returns the gateway URL

Order creation goes through ``services.place_order`` so stock locking,
live-price checks and price snapshots are identical to the web checkout.
Authentication is Django session auth; errors are always JSON.
"""
import json
import re
from decimal import Decimal

from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .forms import CheckoutForm
from .models import Order, ProductVariant
from .selectors import active_products
from .services import (CheckoutError, PaymentError, find_replayed_order, normalize_request_lines,
                       order_matches_request, place_order, request_fingerprint, start_payment)

MAX_PAGE_SIZE = 50
DEFAULT_PAGE_SIZE = 12
MAX_ORDER_LINES = 30
IDEMPOTENCY_KEY_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')


def _error(message, status=400, **extra):
    return JsonResponse({'error': message, **extra}, status=status)


def _money(value):
    """Prices are whole tomans, so money is serialized as an integer."""
    return int(Decimal(value or 0))


def _int_param(request, name, default, minimum=1, maximum=None):
    raw = request.GET.get(name)
    if raw is None or not str(raw).isdigit():
        return default
    value = max(minimum, int(raw))
    return min(value, maximum) if maximum else value


def serialize_variant(variant):
    return {
        'id': variant.id, 'color': variant.color, 'size': variant.size,
        'sku': variant.sku, 'price': _money(variant.effective_price),
        'stock': variant.stock, 'in_stock': variant.stock > 0,
    }


def serialize_product(product, with_variants=False):
    variants = [v for v in product.variants.all() if v.is_active]
    data = {
        'id': product.id, 'name': product.name, 'brand': product.brand,
        'price': _money(product.price),
        'compare_price': _money(product.compare_price) if product.compare_price else None,
        'gender': product.gender, 'shoe_type': product.shoe_type,
        'image': product.display_image_url or None,
        'rating': getattr(product, 'avg_rating', None) and round(product.avg_rating, 1),
        'review_count': getattr(product, 'review_count', 0),
        'in_stock': any(v.stock > 0 for v in variants),
    }
    if with_variants:
        data.update({
            'description': product.descriptions, 'material': product.material,
            'specifications': product.specifications,
            'variants': [serialize_variant(v) for v in variants],
        })
    return data


def serialize_order(order):
    items = list(order.items.all())
    subtotal = sum((i.unit_price * i.quantity for i in items), Decimal('0'))
    return {
        'id': order.id, 'status': order.status, 'payment_status': order.payment_status,
        'tracking_code': order.tracking_code, 'shipping_city': order.shipping_city,
        'ordered_at': order.ordered_at.isoformat() if order.ordered_at else None,
        'subtotal': _money(subtotal), 'shipping_cost': _money(order.shipping_cost),
        'total': _money(subtotal + (order.shipping_cost or 0)),
        'items': [{
            'product_name': i.product_name, 'color': i.color, 'size': i.size, 'sku': i.sku,
            'quantity': i.quantity, 'unit_price': _money(i.unit_price),
            'line_total': _money(i.unit_price * i.quantity),
        } for i in items],
    }


@require_http_methods(['GET'])
def product_list(request):
    page_size = _int_param(request, 'page_size', DEFAULT_PAGE_SIZE, maximum=MAX_PAGE_SIZE)
    page = Paginator(active_products(request.GET), page_size).get_page(request.GET.get('page'))
    return JsonResponse({
        'count': page.paginator.count, 'page': page.number,
        'pages': page.paginator.num_pages,
        'results': [serialize_product(p) for p in page.object_list],
    })


@require_http_methods(['GET'])
def product_detail(request, pid):
    product = active_products({}).filter(pk=pid).first()
    if not product:
        return _error('Product not found.', status=404)
    return JsonResponse(serialize_product(product, with_variants=True))


def _parse_json(request):
    try:
        body = json.loads(request.body.decode('utf-8') or '{}')
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return body if isinstance(body, dict) else None


def _cart_from_items(items):
    """Turn [{'variant_id': 1, 'quantity': 2}] into the cart dict ``place_order`` expects."""
    if not isinstance(items, list) or not items:
        raise CheckoutError('items must be a non-empty list.')
    if len(items) > MAX_ORDER_LINES:
        raise CheckoutError(f'At most {MAX_ORDER_LINES} order lines are allowed.')
    wanted = []
    for entry in items:
        if not isinstance(entry, dict):
            raise CheckoutError('Each item must be an object with variant_id and quantity.')
        variant_id, quantity = entry.get('variant_id'), entry.get('quantity', 1)
        if isinstance(variant_id, bool) or not isinstance(variant_id, int) or variant_id < 1:
            raise CheckoutError('variant_id must be a positive integer.')
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise CheckoutError('quantity must be an integer.')
        wanted.append((variant_id, quantity))
    variants = {v.id: v for v in ProductVariant.objects.filter(pk__in={w[0] for w in wanted})}
    cart = {}
    for index, (variant_id, quantity) in enumerate(wanted):
        variant = variants.get(variant_id)
        if variant is None:
            raise CheckoutError(f'Variant {variant_id} does not exist.')
        cart[str(index)] = {'product_id': variant.product_id, 'variant_id': variant.id, 'quantity': quantity}
    return cart


@require_http_methods(['GET', 'POST'])
def order_collection(request):
    if not request.user.is_authenticated:
        return _error('Authentication required.', status=401)
    if request.method == 'GET':
        orders = Order.objects.filter(user=request.user).prefetch_related('items').order_by('-ordered_at', '-id')
        page = Paginator(orders, _int_param(request, 'page_size', DEFAULT_PAGE_SIZE, maximum=MAX_PAGE_SIZE)).get_page(request.GET.get('page'))
        return JsonResponse({'count': page.paginator.count, 'page': page.number,
                             'results': [serialize_order(o) for o in page.object_list]})

    body = _parse_json(request)
    if body is None:
        return _error('Request body must be a JSON object.')
    form = CheckoutForm({k: body.get(k, '') for k in ('customer_name', 'phone_number', 'shipping_address', 'shipping_city')})
    if not form.is_valid():
        return _error('Invalid order details.', status=422, fields=form.errors.get_json_data())
    key = request.headers.get('Idempotency-Key', '')
    if key and not IDEMPOTENCY_KEY_RE.fullmatch(key):
        return _error('Idempotency-Key must be 8-64 characters: letters, digits, "-" or "_".')
    details = {
        'customer_name': form.cleaned_data['customer_name'],
        'phone_number': form.cleaned_data['phone_number'],
        'shipping_address': form.cleaned_data['shipping_address'],
        'shipping_city': form.cleaned_data.get('shipping_city', ''),
    }
    lines = normalize_request_lines(body.get('items'))
    # The fingerprint covers the WHOLE request (items + customer + address + city), not only the items.
    fingerprint = request_fingerprint(lines=lines, **details) if lines is not None else ''
    replay = find_replayed_order(request.user, key)
    if replay:
        return _replay_or_conflict(replay, fingerprint, lines)
    try:
        order = place_order(
            user=request.user, cart=_cart_from_items(body.get('items')),
            idempotency_key=key, idempotency_fingerprint=fingerprint if key else '', **details,
        )
    except CheckoutError as exc:
        return _error(str(exc), status=409)
    except IntegrityError:  # two identical requests raced; the unique constraint let only one in
        replay = find_replayed_order(request.user, key)
        if replay:
            return _replay_or_conflict(replay, fingerprint, lines)
        raise
    return JsonResponse(serialize_order(order), status=201)


def _replay_or_conflict(order, fingerprint, lines):
    """Replay the stored order only when the retry is the same request; any difference is a 409."""
    if not order_matches_request(order, fingerprint, lines):
        return _error('Idempotency-Key was already used with a different request body.', status=409)
    return _replayed(order)


def _replayed(order):
    response = JsonResponse(serialize_order(order), status=200)
    response['Idempotent-Replayed'] = 'true'
    return response


@require_http_methods(['GET'])
def order_detail(request, order_id):
    if not request.user.is_authenticated:
        return _error('Authentication required.', status=401)
    order = Order.objects.filter(pk=order_id, user=request.user).prefetch_related('items').first()
    if not order:
        return _error('Order not found.', status=404)
    return JsonResponse(serialize_order(order))


@require_http_methods(['POST'])
def order_payment(request, order_id):
    """Start an online payment for one of the caller's unpaid orders; the client opens ``payment_url``."""
    if not request.user.is_authenticated:
        return _error('Authentication required.', status=401)
    order = Order.objects.filter(pk=order_id, user=request.user).prefetch_related('items').first()
    if not order:
        return _error('Order not found.', status=404)
    try:
        url = start_payment(order, callback_url=request.build_absolute_uri(reverse('website:payment_callback')))
    except PaymentError as exc:
        return _error(str(exc), status=409)
    return JsonResponse({'order_id': order.id, 'payment_url': url})
