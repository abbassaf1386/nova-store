from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from ..models import Product, ProductVariant, Order
from ..services import place_order, CheckoutError, build_cart_snapshot


class ProductVariantTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name='کفش تست', price=100000, descriptions='کفش تست')

    def test_variant_effective_price(self):
        variant = ProductVariant.objects.create(product=self.product, color='مشکی', size='42', stock=3)
        self.assertEqual(variant.effective_price, self.product.price)

    def test_variant_unique_combination(self):
        ProductVariant.objects.create(product=self.product, color='سفید', size='41', stock=2)
        with self.assertRaises(Exception):
            ProductVariant.objects.create(product=self.product, color='سفید', size='41', stock=1)


class OrderServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer', password='test-password-123')
        self.product = Product.objects.create(name='کفش رانینگ', price=Decimal('1200000'), descriptions='مناسب دویدن')
        self.variant = ProductVariant.objects.create(product=self.product, color='مشکی', size='42', stock=4, price=Decimal('1250000'))

    @override_settings(NOVA_FREE_SHIPPING_THRESHOLD=1500000)
    def test_checkout_creates_one_order_with_item_snapshot(self):
        order = place_order(
            user=self.user,
            cart={'1:1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': 2}},
            customer_name='خریدار تست', phone_number='09123456789', shipping_address='قم، خیابان تست',
        )
        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)
        self.assertEqual(order.items.count(), 1)
        item = order.items.get()
        self.assertEqual(item.product_name, 'کفش رانینگ')
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.unit_price, Decimal('1250000'))
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 2)
        self.assertEqual(order.subtotal, Decimal('2500000'))
        self.assertEqual(order.total_amount, Decimal('2500000'))

    def test_checkout_rejects_insufficient_stock_without_partial_order(self):
        with self.assertRaises(CheckoutError):
            place_order(
                user=self.user,
                cart={'1:1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': 5}},
                customer_name='خریدار تست', phone_number='09123456789', shipping_address='قم، خیابان تست',
            )
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 4)

    def test_checkout_rejects_product_without_size_color_variants(self):
        plain_product = Product.objects.create(name='کفش بدون تنوع', price=Decimal('500000'), descriptions='تنوع ثبت نشده')
        with self.assertRaises(CheckoutError):
            place_order(
                user=self.user,
                cart={'2:0': {'product_id': plain_product.id, 'variant_id': None, 'quantity': 1}},
                customer_name='خریدار تست', phone_number='09123456789', shipping_address='قم، خیابان تست',
            )
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)

    def test_cart_snapshot_uses_live_price_and_limits_quantity(self):
        lines, subtotal, clean = build_cart_snapshot({'1:1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': 99}})
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]['quantity'], 4)
        self.assertEqual(subtotal, Decimal('5000000'))
        self.assertEqual(clean['1:1']['quantity'], 4)


class OperationalEndpointsTests(TestCase):
    def test_health_endpoint_returns_only_service_status(self):
        response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')
        self.assertNotIn('database', response.json())

    def test_operations_dashboard_requires_admin(self):
        response = self.client.get('/website/ops/')
        self.assertIn(response.status_code, (302, 403))


class HomePageTests(TestCase):
    def test_homepage_uses_bounded_product_sets(self):
        for n in range(20):
            Product.objects.create(name=f'کفش {n}', price=Decimal('100000'), descriptions='آزمایش')
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['Products']), 8)
