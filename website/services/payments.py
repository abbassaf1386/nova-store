"""Online payments: a small gateway interface, a Zarinpal driver and the payment workflow.

Why this shape?  The shop must not care which bank gateway is behind a payment, and it must never
trust what the browser says.  So:

* a *gateway* only knows how to ``start`` a payment and ``verify`` it (``ZarinpalGateway``, or the
  offline ``FakeGateway`` used for local demos and tests);
* the *workflow* (``start_payment`` / ``complete_payment``) owns the rules: the amount is frozen in the
  ``Payment`` row before the customer leaves, a callback is processed exactly once (a refresh is
  harmless), and an order is marked paid only after the gateway confirmed it server-to-server;
* locks are held only for short database steps. The slow network call to the bank is NEVER made while a row lock
  or a transaction is open: the workflow is "claim under a lock -> call the bank -> finish under a lock";
* marking an order paid goes through ``lifecycle.change_state`` like every other state change, so
  sales counters and loyalty points stay correct.

"""
import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from ..models import Notification, Order, Payment
from .lifecycle import change_state

logger = logging.getLogger(__name__)

RIAL_PER_TOMAN = 10  # the shop prices in Toman, Zarinpal's default currency is Rial
ZARINPAL_SUCCESS = 100
ZARINPAL_ALREADY_VERIFIED = 101
# The sandbox accepts any UUID-shaped merchant id.
ZARINPAL_SANDBOX_MERCHANT_ID = '11111111-1111-1111-1111-111111111111'
_MOBILE_RE = re.compile(r'^09\d{9}$')
# A payment that was started but has no authority yet is a start-up in progress in another request.
START_IN_PROGRESS_SECONDS = 60
# A callback that claimed a payment for verification but never finished (crashed worker) can be taken over after this.
VERIFY_STALE_SECONDS = 120


class PaymentError(Exception):
    """A payment problem that is safe to show to the customer."""


class GatewayError(PaymentError):
    """The gateway could not be reached or refused the request."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class StartResult:
    authority: str
    redirect_url: str


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    ref_id: str = ''
    card_pan: str = ''
    code: int | None = None
    message: str = ''


@dataclass(frozen=True)
class PaymentOutcome:
    payment: Payment
    success: bool
    message: str
    pending: bool = False  # another request is verifying this payment right now; show "please wait"


# --------------------------------------------------------------------------- gateways

class ZarinpalGateway:
    """Zarinpal REST API v4 (https://www.zarinpal.com/docs/paymentGateway/connectToGateway)."""
    name = 'zarinpal'

    def __init__(self, merchant_id, *, sandbox=True, timeout=10):
        host = 'https://sandbox.zarinpal.com' if sandbox else 'https://payment.zarinpal.com'
        self.merchant_id = merchant_id
        self.timeout = timeout
        self._api = f'{host}/pg/v4/payment'
        self._start_pay = f'{host}/pg/StartPay/'

    def _post(self, endpoint, payload):
        request = urllib.request.Request(
            f'{self._api}/{endpoint}.json', data=json.dumps(payload).encode('utf-8'), method='POST',
            headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()  # Zarinpal explains validation errors in the body of a 4xx answer
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning('Zarinpal %s failed: %s', endpoint, exc)
            raise GatewayError('ارتباط با درگاه پرداخت برقرار نشد؛ کمی بعد دوباره تلاش کنید.') from exc
        try:
            body = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as exc:
            raise GatewayError('پاسخ نامعتبر از درگاه پرداخت دریافت شد.') from exc
        return body if isinstance(body, dict) else {}

    @staticmethod
    def _error(body):
        errors = body.get('errors')
        if isinstance(errors, list):
            errors = errors[0] if errors else {}
        errors = errors if isinstance(errors, dict) else {}
        return errors.get('code'), str(errors.get('message') or 'درگاه پرداخت درخواست را نپذیرفت.')

    def payment_url(self, authority):
        return f'{self._start_pay}{authority}'

    def start(self, *, amount, callback_url, description, order_id, mobile=''):
        metadata = {'order_id': str(order_id)}
        if _MOBILE_RE.match(mobile or ''):
            metadata['mobile'] = mobile
        body = self._post('request', {
            'merchant_id': self.merchant_id, 'amount': amount * RIAL_PER_TOMAN,
            'callback_url': callback_url, 'description': description, 'metadata': metadata,
        })
        data = body.get('data')
        if isinstance(data, dict) and data.get('code') == ZARINPAL_SUCCESS and data.get('authority'):
            authority = str(data['authority'])
            return StartResult(authority, self.payment_url(authority))
        code, message = self._error(body)
        raise GatewayError(message, code)

    def verify(self, *, amount, authority):
        body = self._post('verify', {
            'merchant_id': self.merchant_id, 'amount': amount * RIAL_PER_TOMAN, 'authority': authority,
        })
        data = body.get('data')
        if isinstance(data, dict) and data.get('code') in {ZARINPAL_SUCCESS, ZARINPAL_ALREADY_VERIFIED}:
            return VerifyResult(True, str(data.get('ref_id', '')), str(data.get('card_pan', '')),
                                data.get('code'), str(data.get('message', '')))
        code, message = self._error(body)
        return VerifyResult(False, code=code, message=message)


class FakeGateway:
    """Offline stand-in used for local demos and tests: the 'bank page' is a view of this project."""
    name = 'fake'
    PREFIX = 'FAKE-'

    def payment_url(self, authority):
        return f"{reverse('website:payment_fake')}?{urlencode({'authority': authority})}"

    def start(self, *, amount, callback_url, description, order_id, mobile=''):
        authority = f'{self.PREFIX}{secrets.token_hex(8)}'
        return StartResult(authority, self.payment_url(authority))

    def verify(self, *, amount, authority):
        if not authority.startswith(self.PREFIX):
            return VerifyResult(False, message='شناسه تراکنش معتبر نیست.')
        return VerifyResult(True, ref_id=authority[len(self.PREFIX):][:10], card_pan='6037-****-****-1234',
                            code=ZARINPAL_SUCCESS, message='Success')


def get_gateway():
    """The gateway chosen by ``NOVA_PAYMENT_GATEWAY`` (validated at start-up in settings.py)."""
    if settings.NOVA_PAYMENT_GATEWAY == 'fake':
        return FakeGateway()
    return ZarinpalGateway(settings.ZARINPAL_MERCHANT_ID or ZARINPAL_SANDBOX_MERCHANT_ID,
                           sandbox=settings.ZARINPAL_SANDBOX, timeout=settings.NOVA_PAYMENT_TIMEOUT)


# --------------------------------------------------------------------------- workflow

def is_payable(order):
    return order.status == 'pending' and order.payment_status == 'unpaid' and order.total_amount > 0


def _grace():
    return timedelta(minutes=settings.NOVA_PAYMENT_GRACE_MINUTES)


def _claim_new_payment(order, gateway):
    """Step 1 of ``start_payment`` (short transaction, order row locked): decide what to do.

    Returns ``(payment, reuse_url)``. ``reuse_url`` is set when the customer already has a live payment page for
    this order (double click, second tab): the same bank page is reused instead of opening a second payment, so an
    order can never be paid twice by accident.
    """
    now = timezone.now()
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if not is_payable(locked):
            raise PaymentError('این سفارش قابل پرداخت نیست.')
        for live in locked.payments.select_for_update().filter(status__in=[Payment.INITIATED, Payment.VERIFYING]):
            if live.status == Payment.VERIFYING:
                raise PaymentError('پرداخت قبلی این سفارش در حال بررسی است؛ چند لحظه بعد دوباره تلاش کنید.')
            age = now - live.created_at
            if live.gateway == gateway.name and live.authority and age < _grace():
                return live, gateway.payment_url(live.authority)
            if not live.authority and age < timedelta(seconds=START_IN_PROGRESS_SECONDS):
                raise PaymentError('پرداخت این سفارش هم‌اکنون در حال ایجاد است؛ چند ثانیه بعد دوباره تلاش کنید.')
            # An old, never-finished attempt: close it. If the customer still pays it, the callback finds it
            # failed and the gateway returns the unverified money by itself.
            live.status, live.message = Payment.FAILED, 'مهلت این تلاش پرداخت تمام شد.'
            live.save(update_fields=['status', 'message'])
        payment = Payment.objects.create(order=locked, gateway=gateway.name, amount=locked.total_amount)
    return payment, ''


def start_payment(order, *, callback_url, gateway=None):
    """Create a ``Payment`` for the order and return the URL the customer must be sent to.

    1. (lock) check the order is payable, refuse parallel attempts, freeze the amount in a new ``Payment`` row;
    2. (no lock) ask the bank for an authority — a slow network call must never hold database locks;
    3. (lock) store the authority, or mark the attempt failed.
    """
    gateway = gateway or get_gateway()
    payment, reuse_url = _claim_new_payment(order, gateway)
    if reuse_url:
        return reuse_url
    try:
        result = gateway.start(amount=int(payment.amount), callback_url=callback_url,
                               description=f'سفارش شماره {order.id} فروشگاه NOVA',
                               order_id=order.id, mobile=order.phone_number or '')
    except GatewayError as exc:
        with transaction.atomic():
            Payment.objects.filter(pk=payment.pk, status=Payment.INITIATED).update(
                status=Payment.FAILED, message=str(exc)[:255], gateway_code=exc.code)
        raise
    with transaction.atomic():
        updated = Payment.objects.filter(pk=payment.pk, status=Payment.INITIATED).update(authority=result.authority)
    if not updated:  # closed by someone else while we were talking to the bank (should be very rare)
        raise PaymentError('پرداخت ایجاد نشد؛ دوباره تلاش کنید.')
    return result.redirect_url


def _fail(payment, message, code=None):
    payment.status, payment.message, payment.gateway_code = Payment.FAILED, message[:255], code
    payment.save(update_fields=['status', 'message', 'gateway_code'])
    return PaymentOutcome(payment, False, message)


def _report(payment):
    """What to show for a payment that is already decided (a refresh or a second callback): change nothing."""
    if payment.status == Payment.VERIFYING:
        return PaymentOutcome(payment, False, 'پرداخت شما در حال بررسی است؛ چند لحظه بعد صفحه را تازه کنید.', pending=True)
    return PaymentOutcome(payment, payment.status == Payment.PAID, payment.message)


def complete_payment(*, authority, gateway_status, gateway=None):
    """Handle the customer's return from the gateway. Safe to call twice (or at the same time) for one authority.

    1. (lock payment + order) check everything, then mark the payment ``verifying`` — this is the claim; a
       concurrent callback sees the claim and only reports "in progress";
    2. (no lock) verify with the bank, server to server;
    3. (lock) record the result; the order becomes paid only if it is still payable.
    """
    gateway = gateway or get_gateway()
    payment = Payment.objects.filter(gateway=gateway.name, authority=authority).first() if authority else None
    if payment is None:
        raise PaymentError('تراکنش پیدا نشد.')

    # ---- step 1: claim
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        stale_claim = (payment.status == Payment.VERIFYING and payment.verifying_started_at
                       and timezone.now() - payment.verifying_started_at > timedelta(seconds=VERIFY_STALE_SECONDS))
        if payment.status != Payment.INITIATED and not stale_claim:
            return _report(payment)
        order = Order.objects.select_for_update().get(pk=payment.order_id)
        if gateway_status != 'OK':
            return _fail(payment, 'پرداخت انجام نشد یا توسط شما لغو شد.')
        if not is_payable(order) or payment.amount != order.total_amount:
            # Not verified on purpose: the gateway returns unverified money to the customer by itself.
            return _fail(payment, 'این سفارش دیگر قابل پرداخت نیست؛ اگر مبلغی کسر شده خودکار برگشت می‌خورد.')
        payment.status, payment.verifying_started_at = Payment.VERIFYING, timezone.now()
        payment.save(update_fields=['status', 'verifying_started_at'])

    # ---- step 2: the bank (no transaction, no lock)
    try:
        result = gateway.verify(amount=int(payment.amount), authority=payment.authority)
    except GatewayError as exc:
        # Unknown outcome: give the claim back so the callback can be retried (verify is idempotent at the bank).
        Payment.objects.filter(pk=payment.pk, status=Payment.VERIFYING).update(
            status=Payment.INITIATED, verifying_started_at=None, message=str(exc)[:255])
        raise

    # ---- step 3: record
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status != Payment.VERIFYING:  # a stale-claim takeover finished first
            return _report(payment)
        order = Order.objects.select_for_update().get(pk=payment.order_id)
        if not result.ok:
            return _fail(payment, result.message or 'پرداخت توسط درگاه تأیید نشد.', result.code)
        payment.ref_id, payment.card_pan = result.ref_id, result.card_pan
        payment.gateway_code, payment.message, payment.verified_at = result.code, result.message[:255], timezone.now()
        if not is_payable(order):
            # The bank took the money but the order was cancelled / paid meanwhile: keep the evidence, tell staff.
            payment.status = Payment.NEEDS_REFUND
            payment.message = 'مبلغ دریافت شد ولی سفارش دیگر قابل پرداخت نبود؛ بازگشت وجه لازم است.'
            payment.save(update_fields=['status', 'ref_id', 'card_pan', 'gateway_code', 'message', 'verified_at'])
            logger.error('Payment %s (ref %s) verified but order %s is not payable: refund needed',
                         payment.pk, payment.ref_id, order.pk)
            return PaymentOutcome(payment, False, payment.message)
        payment.status = Payment.PAID
        payment.save(update_fields=['status', 'ref_id', 'card_pan', 'gateway_code', 'message', 'verified_at'])
        change_state(order, payment_status='paid')
        if order.user_id:
            Notification.objects.create(
                user_id=order.user_id, kind=Notification.KIND_ORDER, title=f'پرداخت سفارش #{order.id} موفق بود',
                body=f'کد پیگیری بانکی: {payment.ref_id}' if payment.ref_id else '',
                url=reverse('website:order_list'))
    return PaymentOutcome(payment, True, 'پرداخت با موفقیت انجام شد.')
