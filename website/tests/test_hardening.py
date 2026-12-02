"""Regression tests for quick-order double submit, API idempotency conflicts, shipping zones and concurrency."""
import json
import threading
from decimal import Decimal

from django.db import connections
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from ..models import Order, Product, ProductVariant
from ..services import CheckoutError, place_order
from ..services.checkout import shipping_cost_for
from .test_lifecycle import ORDER_FIELDS, ShopTestCase


class QuickOrderDoubleSubmitTests(ShopTestCase):
    def payload(self, token):
        return {**ORDER_FIELDS, 'quantity': 1, 'variant_id': self.variant.id, 'order_token': token}

    def test_quick_order_cannot_create_two_orders(self):
        self.client.force_login(self.user)
        token = self.client.get(reverse('website:add_to_cart_form', args=[self.product.pk])).context['quick_order_token']
        url = reverse('website:confirm_order', args=[self.product.pk])
        self.assertEqual(self.client.post(url, self.payload(token)).status_code, 302)
        self.assertEqual(self.client.post(url, self.payload(token)).status_code, 302)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.stock(), 4)

    def test_quick_order_without_token_is_rejected(self):
        self.client.force_login(self.user)
        self.client.post(reverse('website:confirm_order', args=[self.product.pk]), self.payload(''))
        self.assertEqual(Order.objects.count(), 0)


class ApiIdempotencyConflictTests(ShopTestCase):
    def post(self, quantity, key='retry-key-0001'):
        body = {**ORDER_FIELDS, 'items': [{'variant_id': self.variant.id, 'quantity': quantity}]}
        return self.client.post('/website/api/v1/orders/', json.dumps(body), content_type='application/json',
                                HTTP_IDEMPOTENCY_KEY=key)

    def test_same_key_with_different_body_is_a_conflict(self):
        self.client.force_login(self.user)
        self.assertEqual(self.post(2).status_code, 201)
        response = self.post(3)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.stock(), 3)


class NearCitySettingTests(ShopTestCase):
    @override_settings(NOVA_FREE_SHIPPING_THRESHOLD=1500000, NOVA_SHIPPING_CITY_RATES={'near': 50000, 'far': 100000},
                       NOVA_NEAR_CITIES={'اراک'})
    def test_near_cities_come_from_settings(self):
        self.assertEqual(shipping_cost_for(Decimal('1000000'), 'اراک'), Decimal('50000'))
        self.assertEqual(shipping_cost_for(Decimal('1000000'), 'قم'), Decimal('100000'))


class ConcurrentCheckoutTests(TransactionTestCase):
    """Two buyers race for the last pair; exactly one may win. Needs real row locks (PostgreSQL)."""

    def test_last_pair_is_sold_only_once(self):
        from django.contrib.auth.models import User
        product = Product.objects.create(name='Runner', price=Decimal('1000000'), descriptions='x')
        variant = ProductVariant.objects.create(product=product, color='black', size='42', stock=1)
        users = [User.objects.create_user(f'buyer{i}', f'b{i}@example.com', 'Str0ng-Pass!234') for i in range(2)]
        cart = {'1': {'product_id': product.id, 'variant_id': variant.id, 'quantity': 1}}
        barrier, results = threading.Barrier(2), []

        def buy(user):
            try:
                barrier.wait(timeout=10)
                place_order(user=user, cart=cart, **ORDER_FIELDS)
                results.append('ok')
            except CheckoutError:
                results.append('sold_out')
            finally:
                connections.close_all()

        threads = [threading.Thread(target=buy, args=(u,)) for u in users]
        [t.start() for t in threads]
        [t.join(timeout=30) for t in threads]
        variant.refresh_from_db()
        self.assertEqual(sorted(results), ['ok', 'sold_out'])
        self.assertEqual(variant.stock, 0)
        self.assertEqual(Order.objects.count(), 1)
