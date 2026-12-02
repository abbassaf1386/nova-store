from ..models import Category, Order, Product, ProductVariant, WishlistItem
from account.forms import ReviewForm
from account.models import Review, ReviewVote
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, F, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.safestring import mark_safe
import json
from django.views.decorators.http import require_POST
from ..storefront import _decorate_products, build_home_sections
from .common import base_context


def index_view(request):
    return render(request, 'shop/home.html', base_context(request) | build_home_sections(request.user, request.session.get('nova_wishlist', [])))


def product_detail(request, pid):
    product = get_object_or_404(Product, pk=pid, is_active=True)
    Product.objects.filter(pk=product.pk).update(view_count=F('view_count') + 1)
    recent = request.session.get('nova_recently_viewed', [])
    if not isinstance(recent, list):
        recent = []
    request.session['nova_recently_viewed'] = ([product.id] + [int(x) for x in recent if str(x).isdigit() and int(x) != product.id])[:8]
    request.session.modified = True
    product.is_in_wishlist = (WishlistItem.objects.filter(user=request.user, product=product).exists() if request.user.is_authenticated else product.id in request.session.get('nova_wishlist', []))
    variants = product.variants.filter(is_active=True).order_by('color', 'size')
    # Normalize legacy catalog values (spaces/case variants) so options do not repeat.
    variant_rows = list(variants)
    def normalized_label(value):
        return ' '.join(str(value or '').split())
    color_map, size_map = {}, {}
    for variant in variant_rows:
        color = normalized_label(variant.color)
        size = normalized_label(variant.size)
        color_map.setdefault(color.casefold(), color)
        size_map.setdefault(size.casefold(), size)
    colors = sorted(color_map.values(), key=str.casefold)
    sizes = sorted(size_map.values(), key=lambda value: (not value.isdigit(), int(value) if value.isdigit() else value.casefold()))
    # The selector uses canonical color/size labels while preserving each real variant ID.
    variant_options = [{
        'id': variant.id,
        'color': color_map[normalized_label(variant.color).casefold()],
        'size': size_map[normalized_label(variant.size).casefold()],
        'stock': variant.stock,
        'price': str(variant.effective_price),
    } for variant in variant_rows]
    from django.core.paginator import Paginator
    all_reviews_qs = product.review_set.filter(is_approved=True).select_related('user')
    reviews_qs = all_reviews_qs
    selected_rating = request.GET.get('rating', '')
    if selected_rating.isdigit() and 1 <= int(selected_rating) <= 5:
        reviews_qs = reviews_qs.filter(rating=int(selected_rating))
    else:
        selected_rating = ''
    review_sort = request.GET.get('review_sort', 'newest')
    if review_sort == 'helpful':
        reviews_qs = reviews_qs.order_by('-helpful_count', '-created_at')
    elif review_sort == 'highest':
        reviews_qs = reviews_qs.order_by('-rating', '-created_at')
    elif review_sort == 'lowest':
        reviews_qs = reviews_qs.order_by('rating', '-created_at')
    else:
        reviews_qs = reviews_qs.order_by('-created_at')

    if request.method == 'POST':
        if not request.user.is_authenticated:
            messages.error(request, 'برای ثبت نظر، ابتدا وارد حساب خود شوید.')
            return redirect(f'/account/login/?next=/website/product/{pid}/')
        form = ReviewForm(request.POST)
        if form.is_valid():
            Review.objects.update_or_create(
                product=product, user=request.user,
                defaults={'rating': form.cleaned_data['rating'], 'comment': form.cleaned_data['comment'], 'positive_points': form.cleaned_data['positive_points'], 'negative_points': form.cleaned_data['negative_points'], 'recommendation': form.cleaned_data['recommendation'], 'is_approved': False}
            )
            messages.success(request, 'نظر شما ثبت شد و پس از بررسی نمایش داده می‌شود.')
            return redirect('website:product', pid=pid)
    else:
        existing = product.review_set.filter(user=request.user).first() if request.user.is_authenticated else None
        form = ReviewForm(instance=existing)

    review_stats = {i: all_reviews_qs.filter(rating=i).count() for i in range(5, 0, -1)}
    review_total = all_reviews_qs.count()
    reviews_page = Paginator(reviews_qs, 8).get_page(request.GET.get('reviews_page'))
    for review in reviews_page.object_list:
        review.helpful_count = review.votes.filter(is_helpful=True).count()
        review.not_helpful_count = review.votes.filter(is_helpful=False).count()
        review.user_vote = (review.votes.filter(user=request.user).values_list('is_helpful', flat=True).first()
                            if request.user.is_authenticated else None)
    review_avg = product.average_rating()
    verified_users = set(
        Order.objects.filter(
            items__product=product,
            status='delivered',
            payment_status='paid',
            user__isnull=False,
        ).values_list('user_id', flat=True).distinct()
    )
    for review in reviews_qs:
        review.is_verified_purchase = review.user_id in verified_users
    related_base = Product.objects.filter(is_active=True).exclude(pk=product.pk).annotate(
        avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True)),
        review_count=Count('review_set', filter=Q(review_set__is_approved=True)),
    ).order_by('-sales_count', '-view_count', '-id').prefetch_related('category')
    related_groups = []
    related_ids = set()
    # Show similar products in separate, clearly named category groups.
    for category in product.category.all().order_by('name')[:3]:
        items = list(related_base.filter(category=category).distinct()[:8])
        if items:
            related_groups.append({'title': category.name, 'products': items})
            related_ids.update(item.id for item in items)
    # If categories are not assigned, fall back to the same shoe type / audience.
    if not related_groups:
        fallback = related_base
        if product.shoe_type:
            fallback = fallback.filter(shoe_type__iexact=product.shoe_type)
        if product.gender:
            fallback = fallback.filter(gender=product.gender)
        items = list(fallback.distinct()[:8])
        if items:
            related_groups.append({'title': 'مدل‌های هم‌نوع', 'products': items})
            related_ids.update(item.id for item in items)
    related = [item for group in related_groups for item in group['products']]
    wished = set(WishlistItem.objects.filter(user=request.user, product_id__in=related_ids).values_list('product_id', flat=True)) if request.user.is_authenticated else set(request.session.get('nova_wishlist', []))
    for item in related:
        item.is_in_wishlist = item.id in wished

    available = any(variant.stock > 0 for variant in variant_rows)
    product_schema = {
        '@context': 'https://schema.org', '@type': 'Product',
        'name': product.name, 'description': product.descriptions[:5000],
        'sku': product.sku or str(product.pk),
        'offers': {'@type': 'Offer', 'priceCurrency': 'IRR',
                   'price': str(min((v.effective_price for v in variant_rows), default=product.price) * 10),
                   'availability': 'https://schema.org/InStock' if available else 'https://schema.org/OutOfStock',
                   'url': request.build_absolute_uri(request.path)},
    }
    if product.brand:
        product_schema['brand'] = {'@type': 'Brand', 'name': product.brand}
    product_json_ld = mark_safe(json.dumps(product_schema, ensure_ascii=False).replace('</', '<\\/'))

    return render(request, 'shop/product_detail.html', base_context(request) | {
        'product': product, 'product_json_ld': product_json_ld, 'reviews': reviews_page, 'reviews_page': reviews_page, 'review_form': form,
        'average_rating': review_avg, 'review_stats': review_stats, 'review_total': review_total,
        'variants': variants, 'variant_options': variant_options, 'colors': colors, 'sizes': sizes, 'review_sort': review_sort, 'selected_rating': selected_rating,
        'stock_available': any(v.stock > 0 for v in variants),
        'has_any_variants': variants.exists(),
        'related_products': related, 'related_groups': related_groups,
    })


@login_required
@require_POST
def review_helpful(request, review_id):
    from django.db import transaction

    review = get_object_or_404(Review, id=review_id, is_approved=True)
    raw_vote = request.POST.get('vote', 'yes')
    if raw_vote not in {'yes', 'no'}:
        return JsonResponse({'ok': False, 'message': 'رأی نامعتبر است.'}, status=400)

    is_helpful = raw_vote == 'yes'
    # One vote per user/review. Repeated clicks do not create extra votes;
    # choosing the other option updates the existing vote.
    with transaction.atomic():
        vote, created = ReviewVote.objects.get_or_create(
            review=review, user=request.user,
            defaults={'is_helpful': is_helpful},
        )
        changed = created or vote.is_helpful != is_helpful
        if not created and changed:
            vote.is_helpful = is_helpful
            vote.save(update_fields=['is_helpful'])

        helpful_count = ReviewVote.objects.filter(review=review, is_helpful=True).count()
        not_helpful_count = ReviewVote.objects.filter(review=review, is_helpful=False).count()
        Review.objects.filter(pk=review.pk).update(helpful_count=helpful_count)

    return JsonResponse({
        'ok': True,
        'count': helpful_count,
        'not_helpful_count': not_helpful_count,
        'vote': raw_vote,
        'message': 'رأی شما ثبت شد.' if changed else 'رأی شما قبلاً ثبت شده است.',
    })


def search_products(request):
    """Catalog search with multi-select facets (brand, gender, size, color) and live counts."""
    from django.core.paginator import Paginator
    from django.db.models import Max, Min

    get = request.GET
    query = (get.get('q') or '').strip()[:120]
    sort = get.get('sort', 'newest')
    if sort not in {'newest', 'price_asc', 'price_desc', 'name', 'popular', 'rating'}:
        sort = 'newest'
    valid_genders = {'men', 'women', 'unisex', 'kids'}
    brands_sel = [b.strip()[:120] for b in get.getlist('brand') if b.strip()][:20]
    genders_sel = [g for g in get.getlist('gender') if g in valid_genders]
    colors_sel = [c.strip()[:80] for c in get.getlist('color') if c.strip()][:20]
    sizes_sel = [z.strip()[:30] for z in get.getlist('size') if z.strip()][:30]
    cats_sel = [int(c) for c in get.getlist('category') if c.isdigit()][:20]
    shoe_type = (get.get('shoe_type') or '').strip()[:80]
    min_price = ''.join(ch for ch in (get.get('min') or '') if ch.isdigit())[:12]
    max_price = ''.join(ch for ch in (get.get('max') or '') if ch.isdigit())[:12]
    in_stock = get.get('in_stock') == '1'
    on_sale = get.get('on_sale') == '1'

    base = Product.objects.filter(is_active=True)
    products = base.annotate(
        avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True)),
        review_count=Count('review_set', filter=Q(review_set__is_approved=True), distinct=True),
    ).prefetch_related('category', 'variants')
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(descriptions__icontains=query) | Q(brand__icontains=query)
            | Q(sku__icontains=query) | Q(category__name__icontains=query)
            | Q(shoe_type__icontains=query) | Q(material__icontains=query)
        )
    if cats_sel:
        products = products.filter(category__id__in=cats_sel)
    if genders_sel:
        products = products.filter(gender__in=genders_sel)
    if shoe_type:
        products = products.filter(shoe_type__icontains=shoe_type)
    if brands_sel:
        products = products.filter(brand__in=brands_sel)
    if colors_sel:
        products = products.filter(variants__is_active=True, variants__color__in=colors_sel)
    if sizes_sel:
        products = products.filter(variants__is_active=True, variants__size__in=sizes_sel)
    if min_price:
        products = products.filter(price__gte=int(min_price))
    if max_price:
        products = products.filter(price__lte=int(max_price))
    if in_stock:
        products = products.filter(variants__is_active=True, variants__stock__gt=0)
    if on_sale:
        products = products.filter(compare_price__gt=F('price'))
    if sort == 'rating':
        products = products.filter(review_count__gt=0)
    products = products.distinct()

    order = {
        'price_asc': ('price', 'id'), 'price_desc': ('-price', '-id'), 'name': ('name',),
        'popular': ('-sales_count', '-view_count', '-id'),
        'rating': ('-avg_rating', '-review_count', '-id'),
    }.get(sort, ('-created_view', '-id'))
    products = products.order_by(*order)

    page_obj = Paginator(products, 16).get_page(get.get('page'))
    wished = set(WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)) if request.user.is_authenticated else set()
    _decorate_products(page_obj.object_list, wished)

    # Facet data comes from the active catalogue so options always exist.
    active_variants = ProductVariant.objects.filter(is_active=True, product__is_active=True)
    brand_facets = list(base.exclude(brand='').values('brand').annotate(n=Count('id')).order_by('-n', 'brand')[:30])
    color_facets = list(active_variants.values('color').annotate(n=Count('product', distinct=True)).order_by('-n', 'color')[:24])
    size_values = list(active_variants.values_list('size', flat=True).distinct())
    size_values.sort(key=lambda v: (not v.isdigit(), int(v) if v.isdigit() else v.casefold()))
    price_range = base.aggregate(low=Min('price'), high=Max('price'))
    gender_labels = dict(Product._meta.get_field('gender').choices)

    # Active filter chips (label + URL that removes just that one filter).
    def url_without(key, value=None):
        params = get.copy()
        params.pop('page', None)
        if value is None:
            params.pop(key, None)
        else:
            kept = [v for v in params.getlist(key) if v != str(value)]
            params.setlist(key, kept)
        qs = params.urlencode()
        return f'?{qs}' if qs else '?'

    cat_names = {c.id: c.name for c in Category.objects.filter(id__in=cats_sel)}
    chips = []
    if query:
        chips.append({'label': f'جستجو: {query}', 'url': url_without('q')})
    for cid in cats_sel:
        chips.append({'label': cat_names.get(cid, 'دسته'), 'url': url_without('category', cid)})
    for g in genders_sel:
        chips.append({'label': gender_labels.get(g, g), 'url': url_without('gender', g)})
    for b in brands_sel:
        chips.append({'label': b, 'url': url_without('brand', b)})
    for c in colors_sel:
        chips.append({'label': f'رنگ {c}', 'url': url_without('color', c)})
    for z in sizes_sel:
        chips.append({'label': f'سایز {z}', 'url': url_without('size', z)})
    if shoe_type:
        chips.append({'label': shoe_type, 'url': url_without('shoe_type')})
    if min_price:
        chips.append({'label': f'از {int(min_price):,} تومان', 'url': url_without('min')})
    if max_price:
        chips.append({'label': f'تا {int(max_price):,} تومان', 'url': url_without('max')})
    if in_stock:
        chips.append({'label': 'فقط موجود', 'url': url_without('in_stock')})
    if on_sale:
        chips.append({'label': 'تخفیف‌دار', 'url': url_without('on_sale')})

    params = get.copy()
    params.pop('page', None)
    return render(request, 'shop/search.html', base_context(request) | {
        'query': query, 'Products': page_obj.object_list, 'page_obj': page_obj, 'sort': sort,
        'brands_sel': brands_sel, 'genders_sel': genders_sel, 'colors_sel': colors_sel,
        'sizes_sel': sizes_sel, 'cats_sel': cats_sel, 'shoe_type': shoe_type,
        'min_price': min_price, 'max_price': max_price, 'in_stock': in_stock, 'on_sale': on_sale,
        'brand_facets': brand_facets, 'color_facets': color_facets, 'size_facets': size_values,
        'gender_facets': [(k, v) for k, v in gender_labels.items()], 'price_range': price_range,
        'active_chips': chips, 'result_count': page_obj.paginator.count,
        'base_qs': params.urlencode(),
    })


def category_products(request, cat_name):
    cat = get_object_or_404(Category, name=cat_name)
    sort = request.GET.get('sort', 'newest')
    products = Product.objects.filter(category=cat, is_active=True).prefetch_related('category', 'variants')
    if sort == 'price_asc':
        products = products.order_by('price')
    elif sort == 'price_desc':
        products = products.order_by('-price')
    elif sort == 'name':
        products = products.order_by('name')
    else:
        products = products.order_by('-created_view', '-id')
    wished = set(WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)) if request.user.is_authenticated else set()
    products = _decorate_products(list(products), wished)
    return render(request, 'shop/category.html', base_context(request) | {'category_obj': cat, 'products': products, 'sort': sort})


def info_page(request, slug):
    pages = {
        'about': ('درباره NOVA', 'NOVA فروشگاه آنلاین کفش است؛ مشخصات و وضعیت هر کالا باید در همان صفحه محصول بررسی شود.'),
        'shipping': ('هزینه و روش ارسال', 'هزینه ارسال بر اساس گروه مقصد محاسبه می‌شود. نرخ نمایش‌داده‌شده برآورد فروشگاه است و هزینه قطعی به وزن و سرویس حمل‌ونقل بستگی دارد.'),
        'returns': ('شرایط بازگشت کالا', 'برای درخواست بازگشت، شماره سفارش و دلیل درخواست را از طریق پشتیبانی ثبت کنید و پیش از ارسال کالا هماهنگ شوید.'),
        'faq': ('سؤالات متداول', 'پاسخ‌های کوتاه درباره پیگیری سفارش، ارسال، اطلاعات محصول و ارتباط با پشتیبانی.'),
        'trust': ('شفافیت اطلاعات کالا', 'مدل مرجع برند، کالای موجود در فروشگاه، تصویر و ادعای اصالت چهار موضوع جداگانه‌اند و باید مستقل بررسی شوند.'),
    }
    if slug == 'contact':
        return redirect('website:contact', permanent=True)
    if slug not in pages:
        from django.http import Http404
        raise Http404('صفحه پیدا نشد')
    title, body = pages[slug]
    if slug == 'about':
        return render(request, 'shop/about.html', base_context(request) | {'page_title': title, 'page_body': body})
    return render(request, 'shop/info.html', base_context(request) | {
        'page_title': title, 'page_body': body, 'page_slug': slug,
        'shipping_near_fee': getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {}).get('near', getattr(settings, 'NOVA_SHIPPING_NEAR_FEE', 45000)),
        'shipping_far_fee': getattr(settings, 'NOVA_SHIPPING_CITY_RATES', {}).get('far', getattr(settings, 'NOVA_SHIPPING_FAR_FEE', 55000)),
    })


def brand_page(request, brand):
    """Brand storefront page: cover, key numbers, category chips and the brand's products."""
    from django.core.paginator import Paginator
    from django.db.models import Max, Min
    base = Product.objects.filter(is_active=True, brand__iexact=brand)
    if not base.exists():
        from django.http import Http404
        raise Http404('برند پیدا نشد')
    name = base.values_list('brand', flat=True).first()
    sort = request.GET.get('sort', 'newest')
    order = {'price_asc': ('price', 'id'), 'price_desc': ('-price', '-id'), 'popular': ('-sales_count', '-id')}.get(sort, ('-created_view', '-id'))
    products = base.annotate(
        avg_rating=Avg('review_set__rating', filter=Q(review_set__is_approved=True)),
        review_count=Count('review_set', filter=Q(review_set__is_approved=True), distinct=True),
    ).prefetch_related('variants').order_by(*order)
    page_obj = Paginator(products, 16).get_page(request.GET.get('page'))
    wished = set(WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)) if request.user.is_authenticated else set()
    _decorate_products(page_obj.object_list, wished)
    stats = base.aggregate(low=Min('price'), high=Max('price'), total=Count('id'))
    cats = Category.objects.filter(product__in=base).annotate(n=Count('product', distinct=True)).order_by('-n')[:8]
    cover = base.exclude(image='').order_by('-sales_count', '-id').first()
    return render(request, 'shop/brand.html', base_context(request) | {
        'brand_name': name, 'page_obj': page_obj, 'products': page_obj.object_list, 'stats': stats,
        'brand_categories': cats, 'cover': cover, 'sort': sort,
    })
