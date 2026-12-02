from ..models import Product, WishlistItem
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .common import base_context

SESSION_KEY = "nova_wishlist"

def _session_ids(request):
    raw = request.session.get(SESSION_KEY, [])
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(int(x) for x in raw if str(x).isdigit()))

def _items_for(request):
    if request.user.is_authenticated:
        return WishlistItem.objects.filter(user=request.user).select_related('product').order_by('-date_added')
    ids = _session_ids(request)
    products = Product.objects.filter(id__in=ids, is_active=True).select_related().prefetch_related('variants')
    order = {pid: index for index, pid in enumerate(ids)}
    rows = sorted(products, key=lambda p: order.get(p.id, 9999))
    return [{'product': p, 'date_added': None} for p in rows]

@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    if request.user.is_authenticated:
        item, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
        if not created:
            item.delete()
        count = WishlistItem.objects.filter(user=request.user).count()
        in_wishlist = created
    else:
        ids = _session_ids(request)
        in_wishlist = product.id not in ids
        if in_wishlist:
            ids.insert(0, product.id)
        else:
            ids.remove(product.id)
        request.session[SESSION_KEY] = ids[:100]
        request.session.modified = True
        count = len(request.session[SESSION_KEY])
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('ajax') == '1':
        return JsonResponse({'ok': True, 'in_wishlist': in_wishlist, 'count': count, 'product_id': product.id, 'guest': not request.user.is_authenticated})
    referer = request.META.get('HTTP_REFERER', '')
    if referer and url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(referer)
    return redirect('index')

def wishlist_page(request):
    return render(request, 'shop/wishlist.html', base_context(request) | {'wishlist_items': _items_for(request), 'guest_wishlist': not request.user.is_authenticated})
