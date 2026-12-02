"""API idempotency: the SAME key may only be replayed with the SAME whole request (items, customer, address, city)."""
import json

from django.urls import reverse

from ..models import Order
from ..services import place_order
from .test_lifecycle import ORDER_FIELDS, ShopTestCase

KEY = 'retry-key-0001'


class FullBodyIdempotencyTests(ShopTestCase):
    def post(self, *, quantity=2, key=KEY, **overrides):
        body = {**ORDER_FIELDS, 'shipping_city': 'قم',
                'items': [{'variant_id': self.variant.id, 'quantity': quantity}], **overrides}
        return self.client.post(reverse('website:api_orders'), json.dumps(body), content_type='application/json',
                                HTTP_IDEMPOTENCY_KEY=key)

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def assert_conflict_and_nothing_written(self, response):
        self.assertEqual(response.status_code, 409)
        self.assertIn('different request body', response.json()['error'])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.stock(), 3)  # 5 - the 2 pairs of the first request, nothing more

    def test_identical_retry_replays_the_same_order(self):
        first = self.post()
        self.assertEqual(first.status_code, 201)
        again = self.post()
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again['Idempotent-Replayed'], 'true')
        self.assertEqual(again.json()['id'], first.json()['id'])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.stock(), 3)

    def test_different_address_is_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        self.assert_conflict_and_nothing_written(self.post(shipping_address='Tehran, Another Street 99'))

    def test_different_customer_name_is_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        self.assert_conflict_and_nothing_written(self.post(customer_name='Someone Else'))

    def test_different_phone_is_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        self.assert_conflict_and_nothing_written(self.post(phone_number='09350000000'))

    def test_different_city_is_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        self.assert_conflict_and_nothing_written(self.post(shipping_city='تهران'))

    def test_different_items_are_still_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        self.assert_conflict_and_nothing_written(self.post(quantity=3))

    def test_harmless_formatting_differences_are_not_a_conflict(self):
        self.assertEqual(self.post().status_code, 201)
        # Persian digits in the phone number and extra white space are the same request after cleaning.
        again = self.post(phone_number='۰۹۱۲۳۴۵۶۷۸۹', customer_name='  Buyer ', shipping_address='Qom,   Street 1')
        self.assertEqual(again.status_code, 200)
        self.assertEqual(Order.objects.count(), 1)

    def test_item_order_and_split_lines_do_not_matter(self):
        self.assertEqual(self.post(quantity=2).status_code, 201)
        body = {**ORDER_FIELDS, 'shipping_city': 'قم',
                'items': [{'variant_id': self.variant.id, 'quantity': 1}, {'variant_id': self.variant.id, 'quantity': 1}]}
        again = self.client.post(reverse('website:api_orders'), json.dumps(body), content_type='application/json',
                                 HTTP_IDEMPOTENCY_KEY=KEY)
        self.assertEqual(again.status_code, 200)

    def test_the_fingerprint_is_stored_on_the_order(self):
        self.post()
        self.assertEqual(len(Order.objects.get().idempotency_fingerprint), 64)

    def test_keys_are_per_user(self):
        from django.contrib.auth.models import User
        self.assertEqual(self.post().status_code, 201)
        other = User.objects.create_user('other-buyer', 'o@example.com', 'Str0ng-Pass!234')
        self.client.force_login(other)
        self.assertEqual(self.post().status_code, 201)
        self.assertEqual(Order.objects.count(), 2)

    def test_orders_created_before_fingerprints_are_compared_by_items(self):
        legacy = place_order(user=self.user, cart=self.cart(2), idempotency_key=KEY, **ORDER_FIELDS)
        self.assertEqual(legacy.idempotency_fingerprint, '')
        self.assertEqual(self.post(quantity=2).status_code, 200)       # same items: replay
        self.assertEqual(self.post(quantity=3).status_code, 409)       # different items: conflict

    def test_requests_without_a_key_are_never_replayed(self):
        self.assertEqual(self.post(key='').status_code, 201)
        self.assertEqual(self.post(key='').status_code, 201)
        self.assertEqual(Order.objects.count(), 2)
