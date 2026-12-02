"""URL map of the shop. Everything under ``ops/`` is the owner dashboard (superusers only)."""
from django.urls import path

from . import api
from .views import cart, catalog, contact, fitmatch, notifications, ops, ops_catalog, orders, payments, restock, wishlist

app_name = "website"
urlpatterns = [
    # --- JSON API v1
    path("api/v1/products/", api.product_list, name="api_products"),
    path("api/v1/products/<int:pid>/", api.product_detail, name="api_product_detail"),
    path("api/v1/orders/", api.order_collection, name="api_orders"),
    path("api/v1/orders/<int:order_id>/", api.order_detail, name="api_order_detail"),
    path("api/v1/orders/<int:order_id>/payment/", api.order_payment, name="api_order_payment"),

    # --- owner dashboard
    path("ops/", ops.operations_dashboard, name="ops_dashboard"),
    path("ops/orders/", ops.operations_orders, name="ops_orders"),
    path("ops/orders/<int:order_id>/update/", ops.operations_update_order, name="ops_update_order"),
    path("ops/orders/export/", ops.operations_export_orders, name="ops_export_orders"),
    path("ops/inventory/", ops.operations_inventory, name="ops_inventory"),
    path("ops/inventory/variant/<int:variant_id>/stock/", ops.operations_update_stock, name="ops_update_stock"),
    path("ops/notifications/", ops.operations_notifications, name="ops_notifications"),
    path("ops/notifications/dispatch/", ops.operations_dispatch_restock, name="ops_dispatch_restock"),
    path("ops/support/", ops.operations_support, name="ops_support"),
    path("ops/management/", ops.operations_management, name="ops_management"),
    path("ops/products/", ops_catalog.product_list, name="ops_products"),
    path("ops/products/new/", ops_catalog.product_add, name="ops_product_add"),
    path("ops/products/<int:pid>/edit/", ops_catalog.product_edit, name="ops_product_edit"),
    path("ops/products/<int:pid>/delete/", ops_catalog.product_delete, name="ops_product_delete"),

    # --- catalogue
    path("search/", catalog.search_products, name="search"),
    path("products/", catalog.search_products, name="products"),
    path("product/<int:pid>/", catalog.product_detail, name="product"),
    path("brand/<str:brand>/", catalog.brand_page, name="brand"),
    path("category/<str:cat_name>/", catalog.category_products, name="category"),
    path("info/<slug:slug>/", catalog.info_page, name="info"),
    path("review/<int:review_id>/helpful/", catalog.review_helpful, name="review_helpful"),
    path("fit-finder/", fitmatch.fit_finder, name="fit_finder"),
    path("compare/", fitmatch.compare_products, name="compare"),
    path("compare/toggle/<int:pid>/", fitmatch.compare_toggle, name="compare_toggle"),
    path("restock/<int:variant_id>/", restock.request_restock, name="request_restock"),

    # --- cart, checkout, orders, payment
    path("cart/", cart.cart_page, name="cart"),
    path("cart/add/<int:pid>/", cart.cart_add, name="cart_add"),
    path("cart/update/<str:key>/", cart.cart_update, name="cart_update"),
    path("cart/remove/<str:key>/", cart.cart_remove, name="cart_remove"),
    path("checkout/", orders.checkout, name="checkout"),
    path("add/<int:pid>/", orders.add_to_cart_form, name="add_to_cart_form"),
    path("confirm-order/<int:pid>/", orders.confirm_order, name="confirm_order"),
    path("orders/", orders.order_list, name="order_list"),
    path("orders/<int:order_id>/invoice/", orders.invoice, name="invoice"),
    path("orders/<int:order_id>/return/", orders.request_return, name="request_return"),
    path("orders/<int:order_id>/pay/", payments.pay_order, name="order_pay"),
    path("payments/callback/", payments.payment_callback, name="payment_callback"),
    path("payments/fake-gateway/", payments.fake_gateway, name="payment_fake"),
    path("loyalty/", orders.loyalty_page, name="loyalty"),

    # --- customer account helpers
    path("wishlist/", wishlist.wishlist_page, name="wishlist_page"),
    path("wishlist/toggle/<int:product_id>/", wishlist.toggle_wishlist, name="toggle_wishlist"),
    path("notifications/", notifications.notification_list, name="notifications"),
    path("notifications/read-all/", notifications.notification_mark_all_read, name="notifications_read_all"),
    path("notifications/<int:notification_id>/read/", notifications.notification_mark_read, name="notification_read"),
    path("notifications/restock/<int:request_id>/cancel/", notifications.restock_cancel, name="restock_cancel"),

    # --- support
    path("contact/", contact.contact_page, name="contact"),
    path("contact/ticket/<str:token>/", contact.contact_ticket, name="contact_ticket"),
]
