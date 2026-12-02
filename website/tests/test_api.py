from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from ..models import Order, Product, ProductVariant

ORDER_FIELDS = {
    'customer_name': 'Test Buyer',
    'phone_number': '09123456789',
    'shipping_address': 'Qom, Test Street 1',
}


class ProductApiTests(TestCase):
    def setUp(self):
        self.runner = Product.objects.create(name='Runner', brand='Nike', price=Decimal('1200000'), descriptions='x', gender='men')
        self.boot = Product.objects.create(name='Boot', brand='Ecco', price=Decimal('900000'), descriptions='x', gender='women')
        self.hidden = Product.objects.create(name='Hidden', price=Decimal('100'), descriptions='x', is_active=False)
        ProductVariant.objects.create(product=self.runner, color='black', size='42', stock=3)
        ProductVariant.objects.create(product=self.boot, color='brown', size='38', stock=0)

    def names(self, response):
        return {p['name'] for p in response.json()['results']}

    def test_list_hides_inactive_products(self):
        response = self.client.get('/website/api/v1/products/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(response), {'Runner', 'Boot'})
        self.assertEqual(response.json()['count'], 2)

    def test_filters_by_brand_price_and_stock(self):
        self.assertEqual(self.names(self.client.get('/website/api/v1/products/?brand=nike')), {'Runner'})
        self.assertEqual(self.names(self.client.get('/website/api/v1/products/?max=1000000')), {'Boot'})
        self.assertEqual(self.names(self.client.get('/website/api/v1/products/?in_stock=1')), {'Runner'})

    def test_sort_by_price_and_page_size_cap(self):
        response = self.client.get('/website/api/v1/products/?sort=price_asc&page_size=1000')
        self.assertEqual([p['name'] for p in response.json()['results']], ['Boot', 'Runner'])

    def test_detail_includes_variants_and_404s_for_inactive(self):
        response = self.client.get(f'/website/api/v1/products/{self.runner.id}/')
        self.assertEqual(response.status_code, 200)
        variants = response.json()['variants']
        self.assertEqual(len(variants), 1)
        self.assertEqual(variants[0]['price'], 1200000)
        self.assertEqual(self.client.get(f'/website/api/v1/products/{self.hidden.id}/').status_code, 404)

    def test_write_methods_are_rejected(self):
        self.assertEqual(self.client.post('/website/api/v1/products/', {}).status_code, 405)


class OrderApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='api-buyer', password='test-password-123')
        self.other = User.objects.create_user(username='api-other', password='test-password-123')
        self.product = Product.objects.create(name='Runner', price=Decimal('1200000'), descriptions='x')
        self.variant = ProductVariant.objects.create(product=self.product, color='black', size='42', stock=4)

    def post_order(self, items, **overrides):
        import json
        body = {**ORDER_FIELDS, 'items': items, **overrides}
        return self.client.post('/website/api/v1/orders/', json.dumps(body), content_type='application/json')

    def test_anonymous_requests_get_401(self):
        self.assertEqual(self.client.get('/website/api/v1/orders/').status_code, 401)
        self.assertEqual(self.post_order([{'variant_id': self.variant.id, 'quantity': 1}]).status_code, 401)

    @override_settings(NOVA_FREE_SHIPPING_THRESHOLD=1500000)
    def test_create_order_snapshots_price_and_reduces_stock(self):
        self.client.login(username='api-buyer', password='test-password-123')
        response = self.post_order([{'variant_id': self.variant.id, 'quantity': 2}])
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['subtotal'], 2400000)
        self.assertEqual(data['shipping_cost'], 0)
        self.assertEqual(data['items'][0]['quantity'], 2)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 2)

    def test_insufficient_stock_returns_409_and_creates_nothing(self):
        self.client.login(username='api-buyer', password='test-password-123')
        response = self.post_order([{'variant_id': self.variant.id, 'quantity': 9}])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Order.objects.count(), 0)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 4)

    def test_invalid_payloads_are_rejected(self):
        self.client.login(username='api-buyer', password='test-password-123')
        self.assertEqual(self.post_order([]).status_code, 409)
        self.assertEqual(self.post_order([{'variant_id': 'x', 'quantity': 1}]).status_code, 409)
        self.assertEqual(self.post_order([{'variant_id': 999999, 'quantity': 1}]).status_code, 409)
        self.assertEqual(self.post_order([{'variant_id': self.variant.id, 'quantity': 1}], phone_number='abc').status_code, 422)
        bad = self.client.post('/website/api/v1/orders/', 'not json', content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_users_only_see_their_own_orders(self):
        self.client.login(username='api-buyer', password='test-password-123')
        order_id = self.post_order([{'variant_id': self.variant.id, 'quantity': 1}]).json()['id']
        self.assertEqual(self.client.get(f'/website/api/v1/orders/{order_id}/').status_code, 200)
        self.assertEqual(self.client.get('/website/api/v1/orders/').json()['count'], 1)
        self.client.logout()
        self.client.login(username='api-other', password='test-password-123')
        self.assertEqual(self.client.get(f'/website/api/v1/orders/{order_id}/').status_code, 404)
        self.assertEqual(self.client.get('/website/api/v1/orders/').json()['count'], 0)
