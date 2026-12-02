from django.shortcuts import render

from ..models import WishlistItem, Category


def base_context(request=None):
    context = {'categories': Category.objects.all().order_by('name')}
    if request is not None:
        cart = request.session.get('cart', {})
        context['cart_count'] = sum(_positive_int(x.get('quantity', 0), 0) for x in cart.values() if isinstance(x, dict)) if isinstance(cart, dict) else 0
        context['wishlist_count'] = WishlistItem.objects.filter(user=request.user).count() if request.user.is_authenticated else len(request.session.get('nova_wishlist', []))
    return context


def _positive_int(value, default=1):
    try:
        return max(1, min(int(value), 99))
    except (TypeError, ValueError, OverflowError):
        return default


def is_superuser(user):
    return user.is_authenticated and user.is_superuser


def csrf_failure(request, reason=''):
    """Friendly 403 for a rejected form post (expired page, cookies blocked, wrong origin). Never echoes the reason."""
    response = render(request, 'csrf_failure.html', status=403)
    response['Cache-Control'] = 'no-store'
    return response
