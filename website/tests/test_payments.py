"""Online payments: the workflow rules, the demo gateway pages, the JSON API and the Zarinpal driver.

No test talks to the network: ``urlopen`` is replaced for the Zarinpal driver and the offline
``FakeGateway`` plays the bank everywhere else.
"""
import json
from datetime import timedelta
from unittest import mock
from urllib.error import URLError

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import Order, Payment
from ..services import GatewayError, PaymentError, change_state, complete_payment, start_payment
from ..services.payments import FakeGateway, VerifyResult, ZarinpalGateway
from .test_lifecycle import ShopTestCase

CALLBACK = 'http://testserver/website/payments/callback/'


def fake_response(body):
    """What ``urlopen(...)`` returns: a context manager whose ``read()`` gives the JSON body."""
    manager = mock.MagicMock()
    manager.__enter__.return_value.read.return_value = json.dumps(body).encode('utf-8')
    return manager


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class PaymentWorkflowTests(ShopTestCase):
    def start(self, order):
        url = start_payment(order, callback_url=CALLBACK)
        return url, order.payments.get()

    def test_start_freezes_the_amount_and_points_at_the_gateway(self):
        order = self.new_order()
        url, payment = self.start(order)
        self.assertEqual(payment.amount, order.total_amount)
        self.assertEqual(payment.status, Payment.INITIATED)
        self.assertTrue(payment.authority.startswith(FakeGateway.PREFIX))
        self.assertTrue(url.startswith(reverse('website:payment_fake')))

    def test_successful_payment_marks_the_order_paid_exactly_once(self):
        order = self.new_order(quantity=2)
        _, payment = self.start(order)
        outcome = complete_payment(authority=payment.authority, gateway_status='OK')
        self.assertTrue(outcome.success)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.assertEqual(self.sales(), 2)
        # The customer refreshes the callback page: nothing is counted twice.
        again = complete_payment(authority=payment.authority, gateway_status='OK')
        self.assertTrue(again.success)
        self.assertEqual(self.sales(), 2)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.PAID)
        self.assertTrue(payment.ref_id)

    def test_cancelled_payment_leaves_the_order_unpaid_and_retryable(self):
        order = self.new_order()
        _, payment = self.start(order)
        outcome = complete_payment(authority=payment.authority, gateway_status='NOK')
        self.assertFalse(outcome.success)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'unpaid')
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.FAILED)
        start_payment(order, callback_url=CALLBACK)  # a second attempt is allowed
        self.assertEqual(order.payments.count(), 2)

    def test_cancelled_orders_cannot_be_paid(self):
        order = self.new_order()
        change_state(order, status='cancelled')
        with self.assertRaises(PaymentError):
            start_payment(order, callback_url=CALLBACK)

    def test_order_cancelled_while_at_the_bank_is_not_verified(self):
        order = self.new_order()
        _, payment = self.start(order)
        change_state(order, status='cancelled')
        gateway = mock.Mock()
        gateway.name = 'fake'
        outcome = complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway)
        self.assertFalse(outcome.success)
        gateway.verify.assert_not_called()  # unverified money is returned by the gateway itself
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'unpaid')

    def test_gateway_refusing_verification_fails_the_payment(self):
        order = self.new_order()
        _, payment = self.start(order)
        gateway = mock.Mock()
        gateway.name = 'fake'
        gateway.verify.return_value = VerifyResult(False, code=-50, message='amount mismatch')
        outcome = complete_payment(authority=payment.authority, gateway_status='OK', gateway=gateway)
        self.assertFalse(outcome.success)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'unpaid')

    def test_unknown_authority_is_rejected(self):
        with self.assertRaises(PaymentError):
            complete_payment(authority='FAKE-nope', gateway_status='OK')
        with self.assertRaises(PaymentError):
            complete_payment(authority='', gateway_status='OK')

    def test_expiry_job_spares_orders_being_paid_right_now(self):
        order = self.new_order()
        self.start(order)
        Order.objects.filter(pk=order.pk).update(ordered_at=timezone.now() - timedelta(hours=2))
        call_command('expire_unpaid_orders', minutes=30)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')
        Payment.objects.update(created_at=timezone.now() - timedelta(hours=1))
        call_command('expire_unpaid_orders', minutes=30)
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')


@override_settings(NOVA_PAYMENT_GATEWAY='fake')
class PaymentPagesTests(ShopTestCase):
    def test_full_customer_journey_through_the_demo_gateway(self):
        order = self.new_order()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse('website:order_list')),
                            reverse('website:order_pay', args=[order.id]))
        response = self.client.post(reverse('website:order_pay', args=[order.id]))
        self.assertEqual(response.status_code, 302)
        bank_page = self.client.get(response.url)
        self.assertEqual(bank_page.status_code, 200)
        authority = order.payments.get().authority
        back = self.client.post(response.url.split('?')[0], {'authority': authority, 'result': 'success'})
        self.assertEqual(back.status_code, 302)
        result = self.client.get(back.url)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.context['success'])
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')

    def test_customers_cannot_pay_other_peoples_orders(self):
        order = self.new_order()
        self.client.force_login(self.make_other_user())
        self.assertEqual(self.client.post(reverse('website:order_pay', args=[order.id])).status_code, 404)

    def test_payment_start_requires_post_and_login(self):
        order = self.new_order()
        url = reverse('website:order_pay', args=[order.id])
        self.assertEqual(self.client.post(url).status_code, 302)  # to the login page
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_callback_with_garbage_is_a_clean_error_page(self):
        response = self.client.get(reverse('website:payment_callback'), {'Authority': 'x', 'Status': 'OK'})
        self.assertEqual(response.status_code, 400)

    @override_settings(NOVA_PAYMENT_GATEWAY='zarinpal')
    def test_demo_gateway_page_does_not_exist_with_a_real_gateway(self):
        response = self.client.get(reverse('website:payment_fake'), {'authority': 'FAKE-abc'})
        self.assertEqual(response.status_code, 404)

    def test_api_starts_a_payment(self):
        order = self.new_order()
        url = reverse('website:api_order_payment', args=[order.id])
        self.assertEqual(self.client.post(url).status_code, 401)
        self.client.force_login(self.user)
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('payment_url', response.json())
        change_state(order, status='cancelled')
        self.assertEqual(self.client.post(url).status_code, 409)

    def make_other_user(self):
        from django.contrib.auth.models import User
        return User.objects.create_user('other', 'other@example.com', 'Str0ng-Pass!234')


class ZarinpalGatewayTests(SimpleTestCase):
    PATH = 'website.services.payments.urllib.request.urlopen'

    def test_start_sends_rials_to_the_sandbox_and_returns_the_pay_url(self):
        body = {'data': {'code': 100, 'message': 'Success', 'authority': 'A000123'}, 'errors': []}
        with mock.patch(self.PATH, return_value=fake_response(body)) as urlopen:
            result = ZarinpalGateway('merchant-id', sandbox=True).start(
                amount=1000, callback_url='https://shop/cb', description='d', order_id=7, mobile='09120000000')
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, 'https://sandbox.zarinpal.com/pg/v4/payment/request.json')
        payload = json.loads(request.data)
        self.assertEqual(payload['amount'], 10000)  # 1000 Toman = 10,000 Rial
        self.assertEqual(payload['merchant_id'], 'merchant-id')
        self.assertEqual(payload['metadata'], {'order_id': '7', 'mobile': '09120000000'})
        self.assertEqual(result.authority, 'A000123')
        self.assertEqual(result.redirect_url, 'https://sandbox.zarinpal.com/pg/StartPay/A000123')

    def test_live_mode_uses_the_production_hosts_and_skips_a_bad_mobile(self):
        body = {'data': {'code': 100, 'authority': 'A9'}, 'errors': []}
        with mock.patch(self.PATH, return_value=fake_response(body)) as urlopen:
            result = ZarinpalGateway('m', sandbox=False).start(
                amount=5, callback_url='c', description='d', order_id=1, mobile='123')
        self.assertTrue(urlopen.call_args[0][0].full_url.startswith('https://payment.zarinpal.com/'))
        self.assertNotIn('mobile', json.loads(urlopen.call_args[0][0].data)['metadata'])
        self.assertEqual(result.redirect_url, 'https://payment.zarinpal.com/pg/StartPay/A9')

    def test_refused_request_raises_with_the_gateway_code(self):
        body = {'data': [], 'errors': {'code': -9, 'message': 'Validation error'}}
        with mock.patch(self.PATH, return_value=fake_response(body)):
            with self.assertRaises(GatewayError) as caught:
                ZarinpalGateway('m').start(amount=1, callback_url='c', description='d', order_id=1)
        self.assertEqual(caught.exception.code, -9)

    def test_network_failure_becomes_a_gateway_error(self):
        with mock.patch(self.PATH, side_effect=URLError('down')):
            with self.assertRaises(GatewayError):
                ZarinpalGateway('m').verify(amount=1, authority='A1')

    def test_verify_accepts_100_and_101_and_rejects_the_rest(self):
        gateway = ZarinpalGateway('m')
        for code, expected in ((100, True), (101, True)):
            body = {'data': {'code': code, 'ref_id': 123456, 'card_pan': '6037****1234'}, 'errors': []}
            with mock.patch(self.PATH, return_value=fake_response(body)) as urlopen:
                result = gateway.verify(amount=1000, authority='A1')
            self.assertEqual(result.ok, expected)
            self.assertEqual(result.ref_id, '123456')
            self.assertEqual(json.loads(urlopen.call_args[0][0].data)['amount'], 10000)
        body = {'data': [], 'errors': {'code': -51, 'message': 'Payment failed'}}
        with mock.patch(self.PATH, return_value=fake_response(body)):
            result = gateway.verify(amount=1000, authority='A1')
        self.assertFalse(result.ok)
        self.assertEqual(result.code, -51)
