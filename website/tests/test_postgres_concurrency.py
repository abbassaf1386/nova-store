"""Real concurrency tests: they need row-level locks, so they run on PostgreSQL.

They run against the project's PostgreSQL database, so a green test run always means the row locks were exercised.
"""
import threading
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings

from ..models import Order, Payment, Product, ProductVariant
from ..services import CheckoutError, PaymentError, change_state, complete_payment, place_order, start_payment
from ..services.payments import FakeGateway, VerifyResult
from .test_lifecycle import ORDER_FIELDS

CALLBACK = 'http://testserver/website/payments/callback/'


def run_in_threads(count, target):
    barrier, results, errors = threading.Barrier(count), [], []

    def worker(index):
        try:
            barrier.wait(timeout=15)
            results.append(target(index))
        except Exception as exc:  # collected and asserted by the test, never swallowed
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    return results, errors


class PostgresOnly(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user('racer', 'racer@example.com', 'Str0ng-Pass!234')
        self.product = Product.objects.create(name='Runner', price=1000000, descriptions='x')
        self.variant = ProductVariant.objects.create(product=self.product, color='black', size='42', stock=3)

    def new_order(self, quantity=1):
        cart = {'1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': quantity}}
        return place_order(user=self.user, cart=cart, **ORDER_FIELDS)


class RunningOnPostgresGuard(TransactionTestCase):
    def test_ci_postgres_leg_really_uses_postgresql(self):
        self.assertEqual(connection.vendor, 'postgresql')


class CheckoutRaceTests(PostgresOnly):
    def test_ten_buyers_for_three_pairs_sell_exactly_three(self):
        def buy(_):
            try:
                self.new_order(1)
                return 'ok'
            except CheckoutError:
                return 'sold_out'

        results, errors = run_in_threads(10, buy)
        self.assertEqual(errors, [])
        self.assertEqual(results.count('ok'), 3)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 0)
        self.assertEqual(Order.objects.count(), 3)


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class PaymentRaceTests(PostgresOnly):
    def test_parallel_pay_clicks_create_one_payment(self):
        order = self.new_order()

        def click(_):
            try:
                return start_payment(order, callback_url=CALLBACK, gateway=FakeGateway())
            except PaymentError:
                return 'refused'

        results, errors = run_in_threads(8, click)
        self.assertEqual(errors, [])
        self.assertEqual(Payment.objects.filter(order=order).count(), 1)
        urls = {r for r in results if r != 'refused'}
        self.assertLessEqual(len(urls), 1)  # everybody who got a page got the same one

    def test_parallel_callbacks_verify_and_pay_exactly_once(self):
        order = self.new_order(2)
        start_payment(order, callback_url=CALLBACK, gateway=FakeGateway())
        authority = order.payments.get().authority
        gateway = mock.Mock()
        gateway.name = 'fake'
        calls = []

        def slow_verify(**kwargs):
            calls.append(1)
            threading.Event().wait(0.3)  # the bank is slow; every other callback arrives meanwhile
            return VerifyResult(True, ref_id='777', card_pan='6037-****', code=100)

        gateway.verify.side_effect = slow_verify
        results, errors = run_in_threads(
            6, lambda _: complete_payment(authority=authority, gateway_status='OK', gateway=gateway))
        self.assertEqual(errors, [])
        self.assertEqual(len(calls), 1)  # the bank was asked ONCE
        self.assertTrue(any(r.success for r in results))
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.product.refresh_from_db()
        self.assertEqual(self.product.sales_count, 2)  # counted once, not six times
        self.assertEqual(Payment.objects.get(order=order).status, Payment.PAID)

    def test_a_slow_bank_does_not_block_other_orders(self):
        """While one callback waits for the bank, an unrelated order can still be changed: no lock is held."""
        order, other = self.new_order(1), self.new_order(1)
        start_payment(order, callback_url=CALLBACK, gateway=FakeGateway())
        authority = order.payments.get().authority
        in_bank, release = threading.Event(), threading.Event()
        gateway = mock.Mock()
        gateway.name = 'fake'

        def blocking_verify(**kwargs):
            in_bank.set()
            release.wait(timeout=15)
            return VerifyResult(True, ref_id='1', card_pan='x', code=100)

        gateway.verify.side_effect = blocking_verify
        holder = threading.Thread(target=lambda: (
            complete_payment(authority=authority, gateway_status='OK', gateway=gateway), connections.close_all()))
        holder.start()
        self.assertTrue(in_bank.wait(timeout=15))
        try:
            change_state(other, status='cancelled')  # would hang / time out if the bank call held row locks
        finally:
            release.set()
            holder.join(timeout=30)
        other.refresh_from_db()
        self.assertEqual(other.status, 'cancelled')
        self.assertEqual(Order.objects.get(pk=order.pk).payment_status, 'paid')


class CancelVersusPayRaceTests(PostgresOnly):
    def test_cancel_and_payment_always_end_consistent(self):
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock=20)
        for _ in range(5):
            order = self.new_order(1)
            Payment.objects.create(order=order, gateway='fake', amount=order.total_amount, authority=f'FAKE-{order.pk:016d}')
            gateway = mock.Mock()
            gateway.name = 'fake'
            gateway.verify.return_value = VerifyResult(True, ref_id='5', card_pan='x', code=100)

            def act(index, order=order, gateway=gateway):
                if index == 0:
                    return complete_payment(authority=f'FAKE-{order.pk:016d}', gateway_status='OK', gateway=gateway)
                try:
                    return change_state(order, status='cancelled')
                except Exception as exc:
                    return exc

            _, errors = run_in_threads(2, act)
            self.assertEqual(errors, [])
            order.refresh_from_db()
            payment = Payment.objects.get(order=order)
            # Whatever the interleaving, money and order agree: a PAID payment means a paid order, anything else
            # means an unpaid one, and no payment is left half-done.
            self.assertIn(payment.status, {Payment.PAID, Payment.FAILED, Payment.NEEDS_REFUND})
            self.assertEqual(order.payment_status, 'paid' if payment.status == Payment.PAID else 'unpaid')
