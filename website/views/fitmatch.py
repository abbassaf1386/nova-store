from ..models import Product, WishlistItem
from django.contrib import messages
from django.db.models import Avg, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from .common import base_context


def compare_toggle(request, pid):
    """Add/remove a product in the session-based comparison tray (no DB migration)."""
    if request.method != 'POST':
        return redirect('website:compare')
    product = get_object_or_404(Product, pk=pid, is_active=True)
    ids = request.session.get('nova_compare', [])
    if not isinstance(ids, list):
        ids = []
    ids = [int(x) for x in ids if str(x).isdigit()]
    if request.POST.get('action') == 'remove' or product.id in ids:
        ids = [x for x in ids if x != product.id]
        messages.info(request, 'محصول از مقایسه حذف شد.')
    elif len(ids) >= 4:
        messages.warning(request, 'برای مقایسه دقیق، حداکثر ۴ محصول انتخاب کن.')
    else:
        ids.append(product.id)
        messages.success(request, 'محصول به میز مقایسه اضافه شد.')
    request.session['nova_compare'] = ids
    request.session.modified = True
    next_url = request.POST.get('next') or ''
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(next_url)
    return redirect('website:compare')


def compare_products(request):
    ids = request.session.get('nova_compare', [])
    if not isinstance(ids, list):
        ids = []
    products = list(Product.objects.filter(id__in=ids, is_active=True).prefetch_related('category', 'variants'))
    order = {int(pid): index for index, pid in enumerate(ids) if str(pid).isdigit()}
    products.sort(key=lambda product: order.get(product.id, 999))
    for product in products:
        product.compare_rating = product.average_rating()
        product.compare_categories = '، '.join(c.name for c in product.category.all()) or '—'
        active_variants = [v for v in product.variants.all() if v.is_active]
        product.compare_stock = sum(v.stock for v in active_variants) if active_variants else None
        product.compare_sizes = sorted({str(v.size).strip() for v in active_variants if v.size})
        product.compare_colors = sorted({str(v.color).strip() for v in active_variants if v.color})
        product.compare_variant_count = len(active_variants)
    request.session['nova_compare'] = [p.id for p in products]
    return render(request, 'shop/compare.html', base_context(request) | {'compare_products': products})


def fit_finder(request):
    """Explainable product finder based on use case, budget, brand and product metadata."""
    use_case = (request.GET.get('use') or '').strip()
    budget = (request.GET.get('budget') or '').strip()
    brand = (request.GET.get('brand') or '').strip()
    category_id = (request.GET.get('category') or '').strip()
    gender = (request.GET.get('gender') or '').strip()
    shoe_type = (request.GET.get('shoe_type') or '').strip()[:80]
    products = Product.objects.filter(is_active=True).annotate(avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True))).prefetch_related('category', 'tags', 'variants')
    if category_id.isdigit():
        products = products.filter(category__id=int(category_id)).distinct()
    if gender in {'men', 'women', 'unisex', 'kids'}:
        products = products.filter(gender=gender)
    if shoe_type:
        products = products.filter(shoe_type__icontains=shoe_type)
    if brand:
        products = products.filter(brand__icontains=brand)
    try:
        max_budget = int(budget) if budget else None
        if max_budget is not None and max_budget < 0:
            max_budget = None
    except ValueError:
        max_budget = None
    if max_budget is not None:
        products = products.filter(price__lte=max_budget)

    intent_terms = {
        'daily': ('روزمره', 'کژوال', 'daily', 'casual', 'راحت'),
        'walking': ('پیاده', 'راحت', 'walking', 'comfort', 'سبک'),
        'sport': ('ورزشی', 'رانینگ', 'دویدن', 'running', 'sport', 'training'),
        'style': ('استایل', 'خاص', 'fashion', 'classic', 'مدل'),
    }.get(use_case, ())
    # Bound work for large catalogues while ranking from real persisted product attributes.
    products = products.order_by('-sales_count', '-view_count', '-id')[:500]
    ranked = []
    for product in products:
        haystack = ' '.join([product.name or '', product.brand or '', product.descriptions or '', product.shoe_type or '', product.occasion or '', product.material or '', ' '.join(c.name for c in product.category.all())]).casefold()
        score = 0
        reasons = []
        if intent_terms:
            hits = sum(1 for term in intent_terms if term.casefold() in haystack)
            score += min(hits * 12, 36)
            if hits:
                reasons.append('هم‌خوانی با کاربرد انتخابی')
        if product.compare_price and product.compare_price > product.price:
            score += 8
            reasons.append('قیمت پایین‌تر از قیمت قبل')
        rating = round(float(product.avg_rating), 1) if product.avg_rating is not None else 0
        if rating:
            score += round(float(rating) * 4)
            reasons.append(f'امتیاز کاربران {rating} از ۵')
        variant_list = list(product.variants.all())
        active_variants = [variant for variant in variant_list if variant.is_active]
        if variant_list:
            if any(variant.stock > 0 for variant in active_variants):
                score += 10
                reasons.append('دارای تنوع موجود')
            else:
                score -= 20
                reasons.append('تنوع‌ها فعلاً ناموجودند')
        else:
            # Legacy product-level stock is not enough to sell a shoe without size/color variants.
            score -= 20
            reasons.append('اطلاعات سایز و رنگ هنوز ثبت نشده')
        if max_budget is not None:
            score += 10
            reasons.append('داخل بودجه انتخابی')
        product.fit_score = score
        product.fit_reasons = reasons[:3] or ['گزینه‌ای برای بررسی بیشتر']
        ranked.append(product)
    ranked.sort(key=lambda item: (item.fit_score, item.id), reverse=True)
    wished = set(WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)) if request.user.is_authenticated else set()
    for product in ranked:
        product.is_in_wishlist = product.id in wished
        cached_variants = list(product.variants.all())
        product.is_available = any(v.is_active and v.stock > 0 for v in cached_variants)
    return render(request, 'shop/fit_finder.html', base_context(request) | {
        'fit_products': ranked[:12], 'use_case': use_case, 'budget': budget,
        'brand_query': brand, 'selected_category': category_id, 'selected_gender': gender, 'shoe_type': shoe_type,
        'has_filters': bool(use_case or budget or brand or category_id or gender or shoe_type),
    })
