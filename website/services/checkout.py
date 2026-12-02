"""Checkout: cart snapshot, price rules and the atomic, oversell-proof order placement."""
import hashlib
import json
import secrets
from decimal import Decimal

from django.conf import settings
from django.db import transaction

from ..models import Order, OrderItem, Product, ProductVariant, ShippingRate

CHECKOUT_TOKEN_SESSION_KEY = 'checkout_token'
QUICK_ORDER_TOKEN_SESSION_KEY = 'quick_order_token'


class CheckoutError(Exception):
    """A customer-facing checkout validation failure."""


def _valid_id(value):
    try:
        parsed = int(value)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _positive_quantity(value):
    try:
        value = int(value)
    except (TypeError, ValueError, OverflowError):
        return 1
    return max(1, min(value, 99))


def build_cart_snapshot(session_cart):
    """Return normalized cart lines and subtotal using current database prices (3 queries at most)."""
    if not isinstance(session_cart, dict):
        return [], Decimal('0'), {}
    wanted = []
    for key, data in session_cart.items():
        if not isinstance(data, dict):
            continue
        product_id, variant_id = _valid_id(data.get('product_id')), _valid_id(data.get('variant_id'))
        # NOVA sells footwear: a real size/color variant is required for every cart line.
        if product_id and variant_id:
            wanted.append((str(key), product_id, variant_id, _positive_quantity(data.get('quantity'))))
    variants = {v.id: v for v in ProductVariant.objects.select_related('product').filter(
        pk__in={line[2] for line in wanted}, is_active=True, product__is_active=True)}
    lines, normalized, subtotal = [], {}, Decimal('0')
    for key, product_id, variant_id, quantity in wanted:
        variant = variants.get(variant_id)
        if variant is None or variant.product_id != product_id or variant.stock < 1:
            continue
        quantity = min(quantity, variant.stock)
        unit_price = variant.effective_price
        line_total = unit_price * quantity
        subtotal += line_total
        normalized[key] = {'product_id': product_id, 'variant_id': variant.id, 'quantity': quantity}
        lines.append({'key': key, 'product': variant.product, 'variant': variant, 'quantity': quantity,
                      'price': unit_price, 'line_total': line_total})
    return lines, subtotal, normalized


def issue_checkout_token(session, session_key=CHECKOUT_TOKEN_SESSION_KEY):
    """Create a one-time token for an order form (prevents double submit / refresh-resubmit).

    Each form type uses its own ``session_key`` so submitting one form cannot invalidate another open tab.
    """
    token = secrets.token_urlsafe(16)
    session[session_key] = token
    return token


def consume_checkout_token(session, submitted, session_key=CHECKOUT_TOKEN_SESSION_KEY):
    """True exactly once per issued token; a repeated POST of the same form returns False."""
    expected = session.pop(session_key, None)
    return bool(expected) and bool(submitted) and secrets.compare_digest(expected, str(submitted))


def find_replayed_order(user, idempotency_key):
    """Return the order already created with this Idempotency-Key, if any."""
    if not idempotency_key:
        return None
    return Order.objects.filter(user=user, idempotency_key=idempotency_key).prefetch_related('items').first()


def normalize_request_lines(items):
    """[{'variant_id': 1, 'quantity': 2}, ...] -> {variant_id: total_quantity}; ``None`` if it cannot be compared."""
    if not isinstance(items, list):
        return None
    lines = {}
    for entry in items:
        if not isinstance(entry, dict):
            return None
        variant_id, quantity = entry.get('variant_id'), entry.get('quantity', 1)
        if isinstance(variant_id, bool) or not isinstance(variant_id, int):
            return None
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            return None
        lines[variant_id] = lines.get(variant_id, 0) + quantity
    return lines


def request_fingerprint(*, lines, customer_name, phone_number, shipping_address, shipping_city=''):
    """Stable SHA-256 of everything that makes an order request what it is.

    Used with the ``Idempotency-Key``: the same key may be retried, but only with the *same* request. The fields are
    the already-cleaned form values, so harmless differences (Persian vs Latin digits in the phone number, extra
    spaces) do not count as a different request, while a changed address, name, city or item does.
    """
    canonical = {
        'items': sorted([int(variant_id), int(quantity)] for variant_id, quantity in (lines or {}).items()),
        'name': ' '.join(str(customer_name or '').split()),
        'phone': str(phone_number or '').strip(),
        'address': ' '.join(str(shipping_address or '').split()),
        'city': ' '.join(str(shipping_city or '').split()),
    }
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def order_matches_request(order, fingerprint, lines):
    """Does a stored order come from this exact request?

    Orders created before fingerprints existed have none stored; for those only the items can be compared.
    """
    if order.idempotency_fingerprint:
        return bool(fingerprint) and secrets.compare_digest(order.idempotency_fingerprint, fingerprint)
    stored = {}
    for item in order.items.all():
        stored[item.variant_id] = stored.get(item.variant_id, 0) + item.quantity
    return lines is not None and lines == stored


def shipping_cost_for(subtotal, city=''):
    threshold = Decimal(str(getattr(settings, 'NOVA_FREE_SHIPPING_THRESHOLD', 0)))
    rates = getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {})
    city_key = ' '.join(str(city or '').strip().split())
    configured = ShippingRate.objects.filter(city__iexact=city_key, is_active=True).first() if city_key else None
    normalized_rates = {str(key).strip().casefold(): value for key, value in rates.items()}
    if configured:
        fee = configured.fee
    else:
        near_cities = {str(name).strip().casefold() for name in getattr(settings, 'NOVA_NEAR_CITIES', ())}
        # Unknown/blank cities must never receive the cheaper near-city rate.
        zone = 'near' if city_key and city_key.casefold() in near_cities else 'far'
        fee = normalized_rates.get(city_key.casefold(), normalized_rates.get(zone, settings.NOVA_SHIPPING_FAR_FEE))
    return Decimal('0') if threshold > 0 and subtotal >= threshold else Decimal(str(fee))


@transaction.atomic
def place_order(*, user, cart, customer_name, phone_number, shipping_address, shipping_city='',
                idempotency_key='', idempotency_fingerprint=''):
    """Re-read and lock all inventory, snapshot prices, create one order + item rows."""
    if not isinstance(cart, dict) or not cart:
        raise CheckoutError('سبد خرید خالی است.')

    # Merge duplicate product/variant rows before checking stock; this prevents overselling.
    aggregated = {}
    for data in cart.values():
        if not isinstance(data, dict) or not str(data.get('product_id', '')).isdigit():
            continue
        product_id = int(data['product_id'])
        variant_id = _valid_id(data.get('variant_id'))
        try:
            quantity = int(data.get('quantity', 1))
        except (TypeError, ValueError, OverflowError):
            raise CheckoutError('تعداد یکی از کالاها معتبر نیست؛ سبد خرید را اصلاح کنید.')
        if quantity < 1 or quantity > 99:
            raise CheckoutError('تعداد هر کالا باید بین ۱ تا ۹۹ باشد.')
        key = (product_id, variant_id)
        combined = aggregated.get(key, 0) + quantity
        if combined > 99:
            raise CheckoutError('تعداد یک مدل و سایز از حد مجاز بیشتر است.')
        aggregated[key] = combined
    if not aggregated:
        raise CheckoutError('هیچ محصول معتبری در سبد خرید وجود ندارد.')

    # Lock in deterministic product-id order to reduce deadlock risk on databases that support row locks.
    ids = sorted({product_id for product_id, _ in aggregated})
    locked_products = {p.id: p for p in Product.objects.select_for_update().filter(id__in=ids, is_active=True).order_by('id')}
    prepared, subtotal = [], Decimal('0')
    locked_variants = {}
    for product_id, variant_id in sorted(aggregated, key=lambda key: (key[0], key[1] or 0)):
        product = locked_products.get(product_id)
        if not product:
            raise CheckoutError('یکی از محصولات غیرفعال یا حذف شده است؛ سبد خرید را اصلاح کنید.')
        quantity = aggregated[(product_id, variant_id)]
        variant = None
        if variant_id:
            if variant_id not in locked_variants:
                locked_variants[variant_id] = ProductVariant.objects.select_for_update().filter(
                    pk=variant_id, product=product, is_active=True
                ).first()
            variant = locked_variants[variant_id]
        if variant is None:
            # Shoes are always sold as a concrete colour/size, so a line without a valid variant is rejected.
            if not product.variants.exists():
                raise CheckoutError(f'برای «{product.name}» هنوز سایز و رنگ ثبت نشده است؛ فعلاً امکان سفارش وجود ندارد.')
            raise CheckoutError(f'رنگ یا سایز «{product.name}» دیگر معتبر نیست؛ دوباره انتخابش کن.')
        if variant.stock < quantity:
            raise CheckoutError(f'موجودی «{product.name}» تغییر کرده؛ موجودی فعلی این سایز {variant.stock} عدد است.')
        unit_price = variant.effective_price
        subtotal += unit_price * quantity
        prepared.append((product, variant, quantity, unit_price))

    if not prepared:
        raise CheckoutError('هیچ محصول معتبری در سبد خرید وجود ندارد.')

    order = Order.objects.create(
        user=user, customer_name=customer_name, phone_number=phone_number,
        shipping_address=shipping_address, shipping_city=shipping_city,
        shipping_cost=shipping_cost_for(subtotal, shipping_city), payment_status='unpaid', status='pending',
        idempotency_key=idempotency_key or '', idempotency_fingerprint=idempotency_fingerprint or '',
    )
    items = []
    for product, variant, quantity, unit_price in prepared:
        variant.stock -= quantity
        variant.save(update_fields=['stock'])
        items.append(OrderItem(
            order=order, product=product, variant=variant,
            product_name=product.name, sku=variant.sku or product.sku,
            color=variant.color, size=variant.size,
            quantity=quantity, unit_price=unit_price, unit_cost=product.cost_price,
        ))
    OrderItem.objects.bulk_create(items)
    return order
