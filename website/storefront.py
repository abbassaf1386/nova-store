"""Storefront read model: builds the data the home page and product cards need.

Views stay thin (HTTP only); this module owns the queries and display rules.
"""
import os
from pathlib import PurePosixPath

from django.conf import settings
from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone

from .models import Product, ProductVariant, WishlistItem, Category

HERO_THEMES = [
    'linear-gradient(120deg,#0f172a,#1e3a8a 60%,#2563eb)',
    'linear-gradient(120deg,#14532d,#15803d 55%,#65a30d)',
    'linear-gradient(120deg,#4c1d95,#7c3aed 55%,#db2777)',
    'linear-gradient(120deg,#7c2d12,#c2410c 55%,#f59e0b)',
]
LOW_STOCK_THRESHOLD = 10  # pairs left across all sizes before a card shows the "only N left" hint
GENDER_TILES = [('men', 'کفش مردانه'), ('women', 'کفش زنانه'), ('kids', 'کفش بچگانه'), ('unisex', 'کفش یونیسکس')]


def _discount_percent(product):
    """Whole-number discount from the struck-through price, or 0 when there is none."""
    old, new = product.compare_price, product.price
    if old and new is not None and old > new:
        return int(round((old - new) * 100 / old))
    return 0


def cutout_url(product):
    """URL of the transparent PNG cut-out of a product photo (images/cutouts/<stem>.png), or ''."""
    name = getattr(product.image, 'name', '') if product.image else ''
    if not name:
        return ''
    relative = f'images/cutouts/{PurePosixPath(name).stem}.png'
    return f'{settings.MEDIA_URL}{relative}' if os.path.exists(os.path.join(str(settings.MEDIA_ROOT), relative)) else ''


def _decorate_products(products, wished):
    """Attach the display flags the product-card partial needs (uses the prefetched variants)."""
    for product in products:
        product.is_in_wishlist = product.id in wished
        live = [v for v in product.variants.all() if v.is_active and v.stock > 0]
        product.is_available = bool(live)
        product.total_stock = sum(v.stock for v in live)
        product.sizes_available = len(live)
        product.low_stock = bool(live) and product.total_stock <= LOW_STOCK_THRESHOLD
        product.discount_percent = _discount_percent(product)
        product.cutout = cutout_url(product)
    return products


def build_home_sections(user, guest_wishlist_ids=None):
    """All home-page sections. Every one is a bounded query; the catalogue is never loaded whole."""
    now = timezone.now()
    active = Product.objects.filter(is_active=True).annotate(
        avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True)),
        review_count=Count('review_set', filter=Q(review_set__is_approved=True), distinct=True),
    ).prefetch_related('category', 'variants')
    newest = list(active.order_by('-created_view', '-id')[:8])
    featured_qs = active.filter(is_featured=True).filter(Q(featured_start__isnull=True) | Q(featured_start__lte=now)).filter(Q(featured_end__isnull=True) | Q(featured_end__gte=now))
    featured = list(featured_qs.order_by('-id')[:4])
    editor_picks = list(active.filter(is_editor_pick=True).order_by('-id')[:4])
    bestsellers = list(active.filter(sales_count__gt=0).order_by('-sales_count', '-id')[:8])
    reviewed = list(active.filter(review_count__gt=0).order_by('-review_count', '-avg_rating', '-id')[:4])
    # Deals: candidates are bounded, then ranked by the real percentage in Python (portable across databases).
    deal_candidates = list(active.filter(compare_price__gt=F('price')).order_by('-id')[:60])
    deals = sorted(deal_candidates, key=lambda p: (-_discount_percent(p), -p.id))[:8]

    # Hero slider: featured products first, then newest ones that have a photo.
    hero_products, seen = [], set()
    for product in featured + newest:
        if product.id in seen or not product.display_image_url:
            continue
        seen.add(product.id)
        hero_products.append(product)
        if len(hero_products) == 4:
            break
    for index, product in enumerate(hero_products):
        product.hero_theme = HERO_THEMES[index % len(HERO_THEMES)]

    wished = set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True)) if user.is_authenticated else set(guest_wishlist_ids or [])
    for group in (newest, featured, editor_picks, bestsellers, reviewed, deals, hero_products):
        _decorate_products(group, wished)

    gender_tiles = []
    for code, label in GENDER_TILES:
        sample = Product.objects.filter(is_active=True, gender=code).exclude(image='').order_by('-sales_count', '-id').first()
        total = Product.objects.filter(is_active=True, gender=code).count()
        if total:
            gender_tiles.append({'code': code, 'label': label, 'count': total, 'image': sample.image if sample else None})
    brands = list(Product.objects.filter(is_active=True).exclude(brand='').values('brand').annotate(total=Count('id')).order_by('-total', 'brand')[:12])
    promo_new = next((p for p in newest if p.display_image_url and p.id not in {h.id for h in hero_products[:1]}), None)
    promo_best = next((p for p in bestsellers if p.display_image_url), None)

    category_tiles = []
    for cat in Category.objects.annotate(n=Count('product', filter=Q(product__is_active=True), distinct=True)).filter(n__gt=0).order_by('-n', 'name')[:8]:
        sample = Product.objects.filter(is_active=True, category=cat).exclude(image='').order_by('-sales_count', '-id').first()
        if sample:
            category_tiles.append({'name': cat.name, 'count': cat.n, 'cutout': cutout_url(sample), 'image': sample.image})
    # Lightweight per-customer recommendations: purchase history first, then popular products.
    recommended = []
    if getattr(user, 'is_authenticated', False):
        from .models import OrderItem
        purchased_ids = list(OrderItem.objects.filter(order__user=user, order__payment_status='paid').values_list('product_id', flat=True).distinct()[:30])
        preferred_category_ids = list(Product.objects.filter(pk__in=purchased_ids).values_list('category__id', flat=True).distinct())
        if preferred_category_ids:
            recommended = list(active.filter(category__id__in=preferred_category_ids).exclude(id__in=purchased_ids).distinct().order_by('-sales_count', '-view_count', '-created_view')[:8])
    if not recommended:
        recommended = list(active.order_by('-sales_count', '-view_count', '-id')[:8])
    _decorate_products(recommended, wished)

    def _by_gender(code, limit=4):
        rows = list(active.filter(gender=code).order_by('-sales_count', '-id')[:limit])
        return _decorate_products(rows, wished)

    men_products, women_products, kids_products = _by_gender('men'), _by_gender('women'), _by_gender('kids')
    budget_products = _decorate_products(list(active.filter(price__lte=2_300_000).order_by('price', '-id')[:4]), wished)
    live_variants = ProductVariant.objects.filter(is_active=True, product__is_active=True)
    stats = {
        'products': Product.objects.filter(is_active=True).count(),
        'pairs': live_variants.aggregate(total=Sum('stock'))['total'] or 0,
        'categories': len(category_tiles),
        'lines': len(brands),
    }
    max_discount = max((p.discount_percent for p in deals), default=0)
    return {
        'men_products': men_products, 'women_products': women_products, 'kids_products': kids_products,
        'budget_products': budget_products, 'home_stats': stats,
        'category_tiles': category_tiles, 'max_discount': max_discount,
        'Products': newest, 'featured_products': featured, 'editor_picks': editor_picks,
        'bestsellers': bestsellers, 'popular_products': bestsellers[:4], 'reviewed_products': reviewed,
        'deals': deals, 'recommended_products': recommended, 'hero_products': hero_products, 'hero_product': hero_products[0] if hero_products else None,
        'promo_new': promo_new, 'promo_best': promo_best, 'gender_tiles': gender_tiles, 'brands': brands,
        'catalog_total': Product.objects.filter(is_active=True).count(),
    }
