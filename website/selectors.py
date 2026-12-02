"""Read-side queries. Anything that only reads data and is reused lives here."""
from django.db.models import Avg, Count, Q

from .models import Product

SORTS = {
    'newest': ('-created_view', '-id'),
    'price_asc': ('price', 'id'),
    'price_desc': ('-price', '-id'),
    'popular': ('-sales_count', '-view_count', '-id'),
    'name': ('name', 'id'),
}


def active_products(params):
    """Active products filtered/sorted by request-style params (``request.GET`` or a plain dict).

    Supported: q, brand, gender, min, max, color, size, in_stock=1, sort.
    Ratings are annotated here so callers never trigger one query per product.
    """
    qs = Product.objects.filter(is_active=True).annotate(
        avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True)),
        review_count=Count('review_set', filter=Q(review_set__is_approved=True), distinct=True),
    ).prefetch_related('variants')
    q = (params.get('q') or '').strip()[:120]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(brand__icontains=q) | Q(sku__icontains=q))
    brand = (params.get('brand') or '').strip()[:120]
    if brand:
        qs = qs.filter(brand__iexact=brand)
    gender = params.get('gender')
    if gender in {'men', 'women', 'unisex', 'kids'}:
        qs = qs.filter(gender=gender)
    if (params.get('min') or '').isdigit():
        qs = qs.filter(price__gte=int(params['min']))
    if (params.get('max') or '').isdigit():
        qs = qs.filter(price__lte=int(params['max']))
    color = (params.get('color') or '').strip()[:80]
    size = (params.get('size') or '').strip()[:30]
    if color:
        qs = qs.filter(variants__is_active=True, variants__color__iexact=color)
    if size:
        qs = qs.filter(variants__is_active=True, variants__size__iexact=size)
    if params.get('in_stock') == '1':
        qs = qs.filter(variants__is_active=True, variants__stock__gt=0)
    return qs.distinct().order_by(*SORTS.get(params.get('sort'), SORTS['newest']))


