"""Order lifecycle (state machine), stock safety and double-submit protection."""
import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from django.db.models import Sum
from django.test import override_settings

from ..models import Order, Product, ProductVariant
from ..services import InvalidTransition, change_state, place_order
from ..services.checkout import shipping_cost_for

ORDER_FIELDS = {'customer_name': 'Buyer', 'phone_number': '09123456789', 'shipping_address': 'Qom, Street 1'}
# The web checkout form requires a destination province + city (the city must belong to the province);
# place_order() and the API treat them as optional.
CHECKOUT_FIELDS = {**ORDER_FIELDS, 'shipping_province': 'قم', 'shipping_city': 'قم'}


class ShopTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('buyer', 'buyer@example.com', 'Str0ng-Pass!234')
        self.product = Product.objects.create(name='Runner', price=Decimal('1000000'), descriptions='x')
        self.variant = ProductVariant.objects.create(product=self.product, color='black', size='42', stock=5)

    def cart(self, quantity=2):
        return {'1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': quantity}}

    def new_order(self, quantity=2):
        return place_order(user=self.user, cart=self.cart(quantity), **ORDER_FIELDS)

    def stock(self):
        self.variant.refresh_from_db()
        return self.variant.stock

    def sales(self):
        self.product.refresh_from_db()
        return self.product.sales_count


class StateMachineTests(ShopTestCase):
    def test_placing_an_order_reserves_stock(self):
        self.new_order(2)
        self.assertEqual(self.stock(), 3)

    def test_cancel_releases_stock_exactly_once(self):
        order = self.new_order(2)
        change_state(order, status='cancelled')
        self.assertEqual(self.stock(), 5)
        change_state(order, status='cancelled')  # repeating must not release again
        self.assertEqual(self.stock(), 5)

    def test_illegal_jump_is_rejected_and_changes_nothing(self):
        order = self.new_order(2)
        with self.assertRaises(InvalidTransition):
            change_state(order, status='delivered')
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')
        self.assertEqual(self.stock(), 3)

    def test_cancelled_and_delivered_are_final(self):
        cancelled = self.new_order(1)
        change_state(cancelled, status='cancelled')
        with self.assertRaises(InvalidTransition):
            change_state(cancelled, status='processing')
        delivered = self.new_order(1)
        for step in ('processing', 'shipped', 'delivered'):
            change_state(delivered, status=step)
        with self.assertRaises(InvalidTransition):
            change_state(delivered, status='cancelled')

    def test_paid_orders_count_as_sales_and_unpaying_reverts(self):
        order = self.new_order(2)
        change_state(order, payment_status='paid')
        self.assertEqual(self.sales(), 2)
        change_state(order, payment_status='unpaid')
        self.assertEqual(self.sales(), 0)

    def test_cancelling_a_paid_order_reverts_sales_and_stock(self):
        order = self.new_order(2)
        change_state(order, payment_status='paid')
        change_state(order, status='cancelled')
        self.assertEqual(self.sales(), 0)
        self.assertEqual(self.stock(), 5)

    def test_cancelled_order_cannot_be_marked_paid(self):
        order = self.new_order(1)
        change_state(order, status='cancelled')
        with self.assertRaises(InvalidTransition):
            change_state(order, payment_status='paid')


class EntryPointTests(ShopTestCase):
    """Every way of changing an order must share the same rules."""

    def test_expire_command_cancels_stale_orders_and_releases_stock(self):
        stale, fresh = self.new_order(2), self.new_order(1)
        Order.objects.filter(pk=stale.pk).update(ordered_at=timezone.now() - timedelta(hours=2))
        call_command('expire_unpaid_orders', minutes=30)
        stale.refresh_from_db()
        fresh.refresh_from_db()
        self.assertEqual((stale.status, fresh.status), ('cancelled', 'pending'))
        self.assertEqual(self.stock(), 4)  # 5 - 2 - 1 + 2

    def test_owner_dashboard_cancel_releases_stock(self):
        order = self.new_order(2)
        owner = User.objects.create_superuser('owner', 'owner@example.com', 'Str0ng-Pass!234')
        self.client.force_login(owner)
        self.client.post(f'/website/ops/orders/{order.pk}/update/', {'status': 'cancelled'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(self.stock(), 5)

    def test_owner_dashboard_rejects_illegal_jump(self):
        order = self.new_order(1)
        owner = User.objects.create_superuser('owner', 'owner@example.com', 'Str0ng-Pass!234')
        self.client.force_login(owner)
        self.client.post(f'/website/ops/orders/{order.pk}/update/', {'status': 'delivered'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')


class DoubleSubmitTests(ShopTestCase):
    def fill_cart(self):
        session = self.client.session
        session['cart'] = self.cart(1)
        session.save()

    def test_checkout_form_cannot_create_two_orders(self):
        self.client.force_login(self.user)
        self.fill_cart()
        token = self.client.get('/website/checkout/').context['checkout_token']
        first = self.client.post('/website/checkout/', {**CHECKOUT_FIELDS, 'checkout_token': token})
        self.assertEqual(first.status_code, 302)
        self.assertEqual(Order.objects.count(), 1)
        self.fill_cart()  # even with items in the cart again, the used token is dead
        second = self.client.post('/website/checkout/', {**CHECKOUT_FIELDS, 'checkout_token': token})
        self.assertEqual(second.status_code, 302)
        self.assertEqual(Order.objects.count(), 1)

    def test_post_without_token_is_not_accepted(self):
        self.client.force_login(self.user)
        self.fill_cart()
        self.client.get('/website/checkout/')
        self.client.post('/website/checkout/', CHECKOUT_FIELDS)
        self.assertEqual(Order.objects.count(), 0)


class ApiIdempotencyTests(ShopTestCase):
    def post(self, key=None):
        headers = {'HTTP_IDEMPOTENCY_KEY': key} if key else {}
        body = {**ORDER_FIELDS, 'items': [{'variant_id': self.variant.id, 'quantity': 2}]}
        return self.client.post('/website/api/v1/orders/', json.dumps(body), content_type='application/json', **headers)

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_same_key_returns_the_same_order_and_reserves_stock_once(self):
        first = self.post('retry-key-0001')
        second = self.post('retry-key-0001')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second['Idempotent-Replayed'], 'true')
        self.assertEqual(first.json()['id'], second.json()['id'])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.stock(), 3)

    def test_different_keys_create_different_orders(self):
        self.post('retry-key-0001')
        self.post('retry-key-0002')
        self.assertEqual(Order.objects.count(), 2)

    def test_malformed_key_is_rejected(self):
        self.assertEqual(self.post('bad key!').status_code, 400)
        self.assertEqual(Order.objects.count(), 0)


class LoyaltyAndReturnRegressionTests(ShopTestCase):
    def test_loyalty_ledger_supports_payment_reversal_and_repayment(self):
        from ..models import LoyaltyTransaction
        order = self.new_order(2)
        change_state(order, payment_status='paid')
        first_balance = LoyaltyTransaction.objects.filter(order=order).aggregate(
            total=Sum('points')
        )['total']
        self.assertEqual(first_balance, 20)

        change_state(order, payment_status='unpaid')
        reversed_balance = LoyaltyTransaction.objects.filter(order=order).aggregate(
            total=Sum('points')
        )['total']
        self.assertEqual(reversed_balance, 0)

        change_state(order, payment_status='paid')
        final_balance = LoyaltyTransaction.objects.filter(order=order).aggregate(
            total=Sum('points')
        )['total']
        self.assertEqual(final_balance, 20)
        self.assertEqual(LoyaltyTransaction.objects.filter(order=order, transaction_type='earn').count(), 2)

    def test_full_refund_restocks_once_and_reverses_points(self):
        from ..models import ReturnRequest, LoyaltyTransaction
        from ..services.returns import update_return_request, ReturnWorkflowError
        order = self.new_order(2)
        change_state(order, payment_status='paid')
        for step in ('processing', 'shipped', 'delivered'):
            change_state(order, status=step)
        return_request = ReturnRequest.objects.create(
            order=order, user=self.user, reason='کالا با مشخصات سفارش مطابقت ندارد.'
        )
        update_return_request(return_request.pk, status='approved')
        update_return_request(return_request.pk, status='refunded', refund_amount=order.total_amount)
        self.assertEqual(self.stock(), 5)
        self.assertEqual(LoyaltyTransaction.objects.filter(order=order).aggregate(
            total=Sum('points')
        )['total'], 0)
        return_request.refresh_from_db()
        self.assertTrue(return_request.inventory_restocked)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'refunded')
        self.assertEqual(self.sales(), 0)
        with self.assertRaises(ReturnWorkflowError):
            update_return_request(return_request.pk, status='refunded', refund_amount=order.total_amount)
        with self.assertRaises(InvalidTransition):
            change_state(order, payment_status='unpaid')
        self.assertEqual(self.stock(), 5)

    def test_partial_refund_is_rejected_for_order_level_return(self):
        from ..models import ReturnRequest
        from ..services.returns import update_return_request, ReturnWorkflowError
        order = self.new_order(1)
        change_state(order, payment_status='paid')
        for step in ('processing', 'shipped', 'delivered'):
            change_state(order, status=step)
        request = ReturnRequest.objects.create(order=order, user=self.user, reason='درخواست مرجوعی به دلیل مغایرت کالا')
        update_return_request(request.pk, status='approved')
        with self.assertRaises(ReturnWorkflowError):
            update_return_request(request.pk, status='refunded', refund_amount=Decimal('1000'))
        self.assertEqual(self.stock(), 4)


class PublicSeoTests(ShopTestCase):
    def test_sitemap_contains_only_active_product_urls(self):
        inactive = Product.objects.create(name='Hidden', price=Decimal('100000'), descriptions='hidden', is_active=False)
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn(f'/website/product/{self.product.pk}/', body)
        self.assertNotIn(f'/website/product/{inactive.pk}/', body)


class ShippingRateRegressionTests(ShopTestCase):
    @override_settings(NOVA_FREE_SHIPPING_THRESHOLD=1500000, NOVA_SHIPPING_CITY_RATES={'near': 50000, 'far': 100000, 'قم': 45000})
    def test_unknown_or_blank_city_uses_far_rate(self):
        self.assertEqual(shipping_cost_for(Decimal('1000000'), ''), Decimal('100000'))
        self.assertEqual(shipping_cost_for(Decimal('1000000'), 'شهر ناشناخته'), Decimal('100000'))
        self.assertEqual(shipping_cost_for(Decimal('1000000'), 'قم'), Decimal('45000'))

    @override_settings(NOVA_FREE_SHIPPING_THRESHOLD=1500000, NOVA_SHIPPING_CITY_RATES={'near': 50000, 'far': 100000})
    def test_free_shipping_threshold_is_applied_after_city_rate_resolution(self):
        self.assertEqual(shipping_cost_for(Decimal('1500000'), 'قم'), Decimal('0'))
