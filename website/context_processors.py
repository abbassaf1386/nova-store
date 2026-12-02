from django.conf import settings

from .models import Notification, WishlistItem, Category
from .navigation import build_navigation


def store_context(request):
    cart = request.session.get('cart', {}) if hasattr(request, 'session') else {}
    cart_count = 0
    if isinstance(cart, dict):
        for item in cart.values():
            if not isinstance(item, dict):
                continue
            try:
                cart_count += max(0, min(int(item.get('quantity', 0)), 99))
            except (TypeError, ValueError, OverflowError):
                continue
    user = getattr(request, 'user', None)
    authenticated = bool(user and user.is_authenticated)
    wishlist_count = WishlistItem.objects.filter(user=user).count() if authenticated else len(request.session.get('nova_wishlist', []))
    unread = Notification.objects.filter(user=user, is_read=False).count() if authenticated else 0
    nav_groups, nav_categories = build_navigation()
    return {
        'global_categories': Category.objects.all().order_by('name'),
        'nav_groups': nav_groups,
        'nav_categories': nav_categories,
        'cart_count': cart_count,
        'wishlist_count': wishlist_count,
        'unread_notifications': unread,
        'store_info': {**getattr(settings, 'NOVA_STORE_INFO', {}), 'email': getattr(settings, 'NOVA_SUPPORT_EMAIL', '')},
        'free_shipping_threshold': getattr(settings, 'NOVA_FREE_SHIPPING_THRESHOLD', 0),
    }
