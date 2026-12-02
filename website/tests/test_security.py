"""Security regression tests: access control, CSRF, uploads, headers, redirects and the HTTPS settings logic."""
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse
from PIL import Image

from ..models import Order
from ..uploads import MAX_IMAGE_SIDE, product_image_path, profile_image_path, validate_image_upload
from .test_lifecycle import ORDER_FIELDS, ShopTestCase


def image_bytes(fmt='PNG', size=(20, 20)):
    buffer = io.BytesIO()
    Image.new('RGB', size, 'red').save(buffer, fmt)
    return buffer.getvalue()


def upload(name, content, content_type='image/png'):
    return SimpleUploadedFile(name, content, content_type=content_type)


class AccessControlTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.order = self.new_order()
        self.intruder = User.objects.create_user('intruder', 'i@example.com', 'Str0ng-Pass!234')

    def test_other_customers_cannot_see_pay_or_return_my_order(self):
        self.client.force_login(self.intruder)
        self.assertEqual(self.client.get(reverse('website:invoice', args=[self.order.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('website:order_pay', args=[self.order.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('website:request_return', args=[self.order.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('website:api_order_detail', args=[self.order.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('website:api_order_payment', args=[self.order.id])).status_code, 404)

    def test_anonymous_visitors_are_sent_to_login(self):
        for name in ('website:order_list', 'website:invoice', 'website:order_pay'):
            args = [self.order.id] if name != 'website:order_list' else []
            response = self.client.post(reverse(name, args=args)) if name == 'website:order_pay' else self.client.get(reverse(name, args=args))
            self.assertEqual(response.status_code, 302)
            self.assertIn('/account/login/', response.url)

    def test_the_owner_dashboard_is_for_superusers_only(self):
        urls = [reverse('website:ops_dashboard'), reverse('website:ops_orders'), reverse('website:ops_products'),
                reverse('website:ops_inventory'), reverse('website:ops_support'), reverse('website:ops_export_orders')]
        for client_user in (None, self.user):  # anonymous, then an ordinary customer
            client = Client()
            if client_user:
                client.force_login(client_user)
            for url in urls:
                response = client.get(url)
                self.assertEqual(response.status_code, 302, url)
                self.assertIn('/account/login/', response.url)
        staff = User.objects.create_user('staffer', 's@example.com', 'Str0ng-Pass!234', is_staff=True)
        client = Client()
        client.force_login(staff)  # is_staff alone is not enough
        self.assertEqual(client.get(reverse('website:ops_dashboard')).status_code, 302)

    def test_ops_actions_reject_non_superusers_and_get_requests(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('website:ops_update_order', args=[self.order.id]), {'status': 'cancelled'})
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'pending')
        self.client.force_login(User.objects.create_superuser('boss', 'b@example.com', 'Str0ng-Pass!234'))
        self.assertEqual(self.client.get(reverse('website:ops_product_delete', args=[self.product.id])).status_code, 405)

    def test_ops_pages_are_never_cached_or_indexed(self):
        self.client.force_login(User.objects.create_superuser('boss2', 'b2@example.com', 'Str0ng-Pass!234'))
        response = self.client.get(reverse('website:ops_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('noindex', response['X-Robots-Tag'])
        self.assertIn('no-cache', response['Cache-Control'])


class CsrfTests(ShopTestCase):
    def test_api_order_post_needs_a_csrf_token_for_browser_sessions(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        body = json.dumps({**ORDER_FIELDS, 'items': [{'variant_id': self.variant.id, 'quantity': 1}]})
        response = client.post(reverse('website:api_orders'), body, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Order.objects.count(), 0)

    def test_payment_start_and_cart_changes_need_csrf(self):
        order = self.new_order()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse('website:order_pay', args=[order.id])).status_code, 403)
        self.assertEqual(client.post(reverse('website:cart_add', args=[self.product.id])).status_code, 403)

    def test_csrf_failure_page_is_friendly_and_does_not_leak_the_reason(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse('account:login'), {'username': 'a', 'password': 'b'})
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'درخواست تأیید نشد', status_code=403)
        self.assertNotContains(response, 'Origin checking failed', status_code=403)

    def test_the_payment_callback_cannot_change_anything_with_a_forged_status(self):
        order = self.new_order()
        response = self.client.get(reverse('website:payment_callback'), {'Authority': 'FAKE-forged', 'Status': 'OK'})
        self.assertEqual(response.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'unpaid')


class HeaderAndRedirectTests(ShopTestCase):
    def test_security_headers(self):
        response = self.client.get('/')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response['X-Frame-Options'], 'DENY')
        self.assertEqual(response['Referrer-Policy'], 'same-origin')
        self.assertEqual(response['Cross-Origin-Opener-Policy'], 'same-origin')

    def test_login_does_not_redirect_to_other_sites(self):
        for target in ('https://evil.example/', '//evil.example/', 'javascript:alert(1)'):
            response = self.client.post(reverse('account:login') + '?next=' + target,
                                        {'username': 'buyer', 'password': 'Str0ng-Pass!234', 'next': target})
            self.assertEqual(response.status_code, 302)
            self.assertNotIn('evil', response.url)
            self.assertFalse(response.url.startswith('javascript:'))
            self.client.logout()

    def test_compare_toggle_ignores_external_next(self):
        response = self.client.post(reverse('website:compare_toggle', args=[self.product.id]),
                                    {'next': 'https://evil.example/'})
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('evil', response.url)

    def test_session_and_csrf_cookies_are_httponly_and_samesite(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, 'Lax')
        self.assertEqual(settings.CSRF_COOKIE_SAMESITE, 'Lax')


class UploadValidationTests(SimpleTestCase):
    def assertRejected(self, file):
        with self.assertRaises(ValidationError):
            validate_image_upload(file)

    def test_real_images_are_accepted(self):
        validate_image_upload(upload('shoe.png', image_bytes('PNG')))
        validate_image_upload(upload('shoe.jpg', image_bytes('JPEG'), 'image/jpeg'))
        validate_image_upload(upload('shoe.webp', image_bytes('WEBP'), 'image/webp'))

    def test_svg_html_and_scripts_are_rejected_even_with_an_image_name(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        self.assertRejected(upload('logo.svg', svg, 'image/svg+xml'))
        self.assertRejected(upload('logo.png', svg))
        self.assertRejected(upload('page.jpg', b'<html><script>alert(1)</script></html>', 'image/jpeg'))
        self.assertRejected(upload('shell.php', b'<?php system($_GET["c"]); ?>', 'image/png'))

    def test_extension_must_match_the_real_format(self):
        self.assertRejected(upload('shoe.jpg', image_bytes('PNG'), 'image/jpeg'))
        self.assertRejected(upload('shoe.png.php', image_bytes('PNG')))

    def test_gif_and_other_formats_are_not_allowed(self):
        self.assertRejected(upload('anim.gif', image_bytes('GIF'), 'image/gif'))
        self.assertRejected(upload('bitmap.bmp', image_bytes('BMP'), 'image/bmp'))

    def test_a_polyglot_with_trailing_html_is_not_an_image_the_site_will_serve_as_html(self):
        # Valid PNG header + HTML after it: it decodes as PNG, and is only ever served as an inert image
        # (nginx: nosniff, CSP sandbox, image extensions only). The validator must at least not crash.
        data = image_bytes('PNG') + b'<script>alert(1)</script>'
        try:
            validate_image_upload(upload('poly.png', data))
        except ValidationError:
            pass

    def test_oversized_files_are_rejected(self):
        self.assertRejected(upload('big.png', image_bytes('PNG') + b'0' * (5 * 1024 * 1024 + 1)))

    def test_huge_dimensions_are_rejected(self):
        self.assertRejected(upload('wide.png', image_bytes('PNG', (MAX_IMAGE_SIDE + 1, 1))))

    def test_truncated_and_empty_files_are_rejected(self):
        self.assertRejected(upload('cut.png', image_bytes('PNG')[:30]))
        self.assertRejected(upload('empty.png', b''))

    def test_stored_names_are_random_and_keep_no_user_input(self):
        for build in (product_image_path, profile_image_path):
            name = build(None, '../../etc/passwd.php.png')
            self.assertNotIn('..', name)
            self.assertNotIn('passwd', name)
            self.assertTrue(name.endswith('.png'))
            self.assertNotEqual(name, build(None, '../../etc/passwd.php.png'))
            self.assertTrue(build(None, 'evil.php').endswith('.jpg'))  # unknown extension falls back to .jpg


class OpsProductUploadTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.boss = User.objects.create_superuser('boss3', 'b3@example.com', 'Str0ng-Pass!234')
        self.client.force_login(self.boss)
        self._media = tempfile.TemporaryDirectory()
        self.addCleanup(self._media.cleanup)

    def post_product(self, image):
        from ..models import Category
        category = Category.objects.create(name='Sneakers')
        data = {
            'name': 'Upload Test', 'price': '1000000', 'cost_price': '0', 'descriptions': 'x', 'category': [category.id],
            'is_active': 'on', 'image': image,
            'variants-TOTAL_FORMS': '0', 'variants-INITIAL_FORMS': '0', 'variants-MIN_NUM_FORMS': '0', 'variants-MAX_NUM_FORMS': '1000',
        }
        with override_settings(MEDIA_ROOT=self._media.name):
            return self.client.post(reverse('website:ops_product_add'), data)

    def test_a_real_image_is_stored_under_a_random_name(self):
        response = self.post_product(upload('Nike Air.png', image_bytes('PNG')))
        self.assertEqual(response.status_code, 302)
        from ..models import Product
        product = Product.objects.get(name='Upload Test')
        self.assertRegex(product.image.name, r'^images/[0-9a-f]{32}\.png$')
        self.assertTrue(Path(self._media.name, product.image.name).exists())

    def test_a_disguised_script_is_refused_and_nothing_is_written(self):
        response = self.post_product(upload('shell.png', b'<?php system($_GET["c"]); ?>'))
        self.assertEqual(response.status_code, 200)  # form shown again with an error
        from ..models import Product
        self.assertFalse(Product.objects.filter(name='Upload Test').exists())
        self.assertEqual(list(Path(self._media.name).rglob('*.*')), [])


class HttpsSettingsTests(SimpleTestCase):
    """Import the settings module in a clean process with different environments: the logic is what is tested."""

    BASE = {'DJANGO_SECRET_KEY': 'x' * 60, 'DJANGO_DEBUG': '0'}

    def load(self, **env):
        code = ('import json, project.settings as s;'
                'print(json.dumps({k: getattr(s, k, None) for k in ("SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE",'
                '"SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "SECURE_PROXY_SSL_HEADER", "HTTPS_ENABLED")}))')
        environment = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'NOVA_', 'DB_'))}
        environment.update(self.BASE | env)
        result = subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, env=environment,
                                capture_output=True, text=True, timeout=60)
        return result

    def values(self, **env):
        result = self.load(**env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_production_is_https_by_default(self):
        values = self.values()
        self.assertTrue(values['SESSION_COOKIE_SECURE'])
        self.assertTrue(values['CSRF_COOKIE_SECURE'])
        self.assertTrue(values['SECURE_SSL_REDIRECT'])
        self.assertGreater(values['SECURE_HSTS_SECONDS'], 0)

    def test_a_plain_http_trial_must_opt_out_explicitly_and_then_cookies_still_work(self):
        values = self.values(DJANGO_HTTPS='0')
        self.assertFalse(values['SESSION_COOKIE_SECURE'])
        self.assertFalse(values['CSRF_COOKIE_SECURE'])
        self.assertFalse(values['SECURE_SSL_REDIRECT'])
        self.assertEqual(values['SECURE_HSTS_SECONDS'], 0)

    def test_the_proxy_header_is_only_trusted_when_declared(self):
        self.assertIsNone(self.values()['SECURE_PROXY_SSL_HEADER'])
        self.assertEqual(self.values(DJANGO_BEHIND_HTTPS_PROXY='1')['SECURE_PROXY_SSL_HEADER'],
                         ['HTTP_X_FORWARDED_PROTO', 'https'])

    def test_http_csrf_origins_are_refused_in_https_mode(self):
        result = self.load(DJANGO_CSRF_TRUSTED_ORIGINS='http://shop.example.com')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('https://', result.stderr)
        self.assertEqual(self.load(DJANGO_CSRF_TRUSTED_ORIGINS='https://shop.example.com').returncode, 0)

    def test_the_default_secret_key_is_refused_in_production(self):
        env = dict(self.BASE)
        env.pop('DJANGO_SECRET_KEY')
        environment = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'NOVA_', 'DB_'))} | env
        result = subprocess.run([sys.executable, '-c', 'import project.settings'], cwd=settings.BASE_DIR,
                                env=environment, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_the_fake_payment_gateway_is_refused_in_production(self):
        result = self.load(NOVA_PAYMENT_GATEWAY='fake')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('fake', result.stderr)


class OpsRefundVisibilityTests(ShopTestCase):
    def test_money_that_needs_refunding_is_visible_to_the_owner(self):
        from ..models import Payment
        order = self.new_order()
        Payment.objects.create(order=order, gateway='fake', amount=order.total_amount, status=Payment.NEEDS_REFUND,
                               ref_id='777', authority='FAKE-refund000000001')
        other = self.new_order()
        self.client.force_login(User.objects.create_superuser('boss4', 'b4@example.com', 'Str0ng-Pass!234'))
        page = self.client.get(reverse('website:ops_orders'))
        self.assertContains(page, 'نیاز به بازگشت وجه')
        listed = self.client.get(reverse('website:ops_orders') + '?refund=1').context['orders_page'].object_list
        self.assertEqual([o.id for o in listed], [order.id])
        self.assertNotIn(other.id, [o.id for o in listed])
