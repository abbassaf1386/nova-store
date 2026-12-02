"""Payment workflow under stress: no network call inside a transaction, no double payment, no lost money.

These use ``TransactionTestCase`` because ``TestCase`` wraps every test in one big transaction, which would hide
exactly what is being checked here (``connection.in_atomic_block`` is always True inside a ``TestCase``).
"""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from ..models import Order, Payment, Product, ProductVariant
from ..services import (GatewayError, InvalidTransition, PaymentError, change_state, complete_payment,
                        place_order, start_payment)
from ..services.payments import FakeGateway, StartResult, VerifyResult
from .test_lifecycle import ORDER_FIELDS

CALLBACK = 'http://testserver/website/payments/callback/'


class PaymentTransactionTestCase(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user('payer', 'payer@example.com', 'Str0ng-Pass!234')
        self.product = Product.objects.create(name='Runner', price=1000000, descriptions='x')
        self.variant = ProductVariant.objects.create(product=self.product, color='black', size='42', stock=5)
        cart = {'1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': 2}}
        self.order = place_order(user=self.user, cart=cart, **ORDER_FIELDS)

    def started(self):
        start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        return self.order.payments.get()

    def gateway(self, verify=None):
        gateway = mock.Mock()
        gateway.name = 'fake'
        gateway.verify.return_value = verify or VerifyResult(True, ref_id='123456', card_pan='6037-****', code=100)
        return gateway


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class NoNetworkInsideTransactionTests(PaymentTransactionTestCase):
    def test_start_calls_the_bank_outside_any_transaction(self):
        seen = []

        class Spy(FakeGateway):
            def start(self, **kwargs):
                seen.append(connection.in_atomic_block)
                return super().start(**kwargs)

        start_payment(self.order, callback_url=CALLBACK, gateway=Spy())
        self.assertEqual(seen, [False])

    def test_verify_calls_the_bank_outside_any_transaction(self):
        payment = self.started()
        seen = []
        gateway = self.gateway()
        gateway.verify.side_effect = lambda **kw: seen.append(connection.in_atomic_block) or VerifyResult(True, ref_id='1')
        self.assertTrue(complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway).success)
        self.assertEqual(seen, [False])


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class StartPaymentRulesTests(PaymentTransactionTestCase):
    def test_a_second_click_reuses_the_live_bank_page(self):
        first = start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        second = start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        self.assertEqual(first, second)
        self.assertEqual(self.order.payments.count(), 1)

    def test_start_is_refused_while_a_payment_is_being_verified(self):
        payment = self.started()
        Payment.objects.filter(pk=payment.pk).update(status=Payment.VERIFYING, verifying_started_at=timezone.now())
        with self.assertRaises(PaymentError):
            start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())

    def test_start_is_refused_while_another_request_is_still_creating_one(self):
        Payment.objects.create(order=self.order, gateway='fake', amount=self.order.total_amount)  # no authority yet
        with self.assertRaises(PaymentError):
            start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        self.assertEqual(self.order.payments.count(), 1)

    def test_an_old_unfinished_attempt_is_closed_and_replaced(self):
        old = self.started()
        Payment.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=1))
        start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        old.refresh_from_db()
        self.assertEqual(old.status, Payment.FAILED)
        self.assertEqual(self.order.payments.filter(status=Payment.INITIATED).count(), 1)

    def test_a_failing_bank_request_marks_the_attempt_failed_and_allows_a_retry(self):
        gateway = mock.Mock()
        gateway.name = 'fake'
        gateway.start.side_effect = GatewayError('down', code=-1)
        with self.assertRaises(GatewayError):
            start_payment(self.order, callback_url=CALLBACK, gateway=gateway)
        self.assertEqual(self.order.payments.get().status, Payment.FAILED)
        start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())
        self.assertEqual(self.order.payments.count(), 2)

    def test_paid_orders_cannot_start_another_payment(self):
        payment = self.started()
        complete_payment(authority=payment.authority, gateway_status='OK', gateway=self.gateway())
        with self.assertRaises(PaymentError):
            start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class CompletePaymentRulesTests(PaymentTransactionTestCase):
    def test_a_callback_during_verification_only_reports_progress(self):
        payment = self.started()
        Payment.objects.filter(pk=payment.pk).update(status=Payment.VERIFYING, verifying_started_at=timezone.now())
        gateway = self.gateway()
        outcome = complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway)
        self.assertTrue(outcome.pending)
        self.assertFalse(outcome.success)
        gateway.verify.assert_not_called()

    def test_a_crashed_verification_can_be_taken_over_after_a_while(self):
        payment = self.started()
        Payment.objects.filter(pk=payment.pk).update(
            status=Payment.VERIFYING, verifying_started_at=timezone.now() - timedelta(minutes=10))
        outcome = complete_payment(authority=payment.authority, gateway_status='OK', gateway=self.gateway())
        self.assertTrue(outcome.success)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'paid')

    def test_a_network_error_while_verifying_gives_the_claim_back(self):
        payment = self.started()
        gateway = self.gateway()
        gateway.verify.side_effect = GatewayError('timeout')
        with self.assertRaises(GatewayError):
            complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.INITIATED)
        self.assertIsNone(payment.verifying_started_at)
        # the customer reloads the callback page: it works the second time
        gateway.verify.side_effect = None
        self.assertTrue(complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway).success)

    def test_an_order_cannot_be_cancelled_while_its_payment_is_being_verified(self):
        payment = self.started()
        Payment.objects.filter(pk=payment.pk).update(status=Payment.VERIFYING, verifying_started_at=timezone.now())
        with self.assertRaises(InvalidTransition):
            change_state(self.order, status='cancelled')
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'pending')

    def test_money_taken_for_an_order_that_became_unpayable_is_flagged_for_refund(self):
        payment = self.started()
        gateway = self.gateway()

        def cancel_behind_our_back(**kwargs):  # e.g. a direct database change; the service guard cannot see it
            Order.objects.filter(pk=self.order.pk).update(status='cancelled')
            return VerifyResult(True, ref_id='999', card_pan='6037-****', code=100)

        gateway.verify.side_effect = cancel_behind_our_back
        outcome = complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway)
        self.assertFalse(outcome.success)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.NEEDS_REFUND)
        self.assertEqual(payment.ref_id, '999')
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'unpaid')  # never "paid" for a cancelled order

    def test_two_payments_for_one_order_cannot_both_mark_it_paid(self):
        first = self.started()
        second = Payment.objects.create(order=self.order, gateway='fake', amount=self.order.total_amount,
                                        authority='FAKE-second00000001')
        self.assertTrue(complete_payment(authority=first.authority, gateway_status='OK', gateway=self.gateway()).success)
        outcome = complete_payment(authority=second.authority, gateway_status='OK', gateway=self.gateway())
        self.assertFalse(outcome.success)
        second.refresh_from_db()
        self.assertEqual(second.status, Payment.FAILED)  # order no longer payable: refused before the bank is asked
        self.product.refresh_from_db()
        self.assertEqual(self.product.sales_count, 2)  # counted once

    def test_a_refused_verification_fails_the_payment_and_keeps_the_order_payable(self):
        payment = self.started()
        gateway = self.gateway(VerifyResult(False, code=-50, message='amount mismatch'))
        self.assertFalse(complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway).success)
        self.order.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_status), ('pending', 'unpaid'))
        start_payment(self.order, callback_url=CALLBACK, gateway=FakeGateway())  # can try again
        self.assertEqual(self.order.payments.count(), 2)


class StartResultSanityTests(TransactionTestCase):
    def test_fake_gateway_url_is_built_from_the_authority(self):
        gateway = FakeGateway()
        self.assertIn('FAKE-abc', gateway.payment_url('FAKE-abc'))
        self.assertIsInstance(gateway.start(amount=1, callback_url='c', description='d', order_id=1), StartResult)
