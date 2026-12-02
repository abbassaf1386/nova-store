import re

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from ..events import password_changed
from ..forms import IdentifierLoginForm
from ..models import Profile
from ..services.identity import find_user, normalize_phone

PASSWORD = 'Str0ng-Pass!234'
NEW_PASSWORD = 'N3w-Str0ng-Pass!567'
LOCKED = IdentifierLoginForm.error_messages['locked']
INVALID = IdentifierLoginForm.error_messages['invalid_login']


class NormalizePhoneTests(SimpleTestCase):
    def test_equivalent_formats_normalise_to_local_digits(self):
        for raw in ['09123456789', '۰۹۱۲۳۴۵۶۷۸۹', '+98 912 345 6789', '0098-912-345-6789', '9123456789', '98 912 345 6789']:
            self.assertEqual(normalize_phone(raw), '09123456789', raw)

    def test_empty_values(self):
        self.assertEqual(normalize_phone(''), '')
        self.assertEqual(normalize_phone(None), '')


class AuthTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('ali', 'ali@example.com', PASSWORD, first_name='Ali')
        self.user.profile.phone_number = '09121112233'
        self.user.profile.save()


class FindUserTests(AuthTestCase):
    def test_finds_by_username_email_and_phone(self):
        for identifier in ['ali', 'ALI', 'ali@example.com', 'Ali@Example.com', '09121112233', '+98 912 111 2233']:
            self.assertEqual(find_user(identifier), self.user, identifier)

    def test_unknown_or_empty(self):
        self.assertIsNone(find_user('nobody'))
        self.assertIsNone(find_user('  '))
        self.assertIsNone(find_user(None))


class LoginTests(AuthTestCase):
    url = '/account/login/'

    def login(self, identifier, password=PASSWORD, **extra):
        return self.client.post(extra.pop('url', self.url), {'username': identifier, 'password': password}, **extra)

    def test_login_with_each_identifier(self):
        for identifier in ['ali', 'ali@example.com', '09121112233', '۰۹۱۲۱۱۱۲۲۳۳', '+98 912 111 2233']:
            self.client.logout()
            response = self.login(identifier)
            self.assertEqual(response.status_code, 302, identifier)
            self.assertEqual(self.client.session['_auth_user_id'], str(self.user.pk))

    def test_wrong_password_and_unknown_user_share_one_generic_message(self):
        for identifier in ['ali', 'ghost']:
            response = self.login(identifier, 'wrong')
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, INVALID)
            self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save()
        self.assertContains(self.login('ali'), INVALID)

    @override_settings(LOGIN_MAX_ATTEMPTS=3)
    def test_repeated_failures_lock_even_the_correct_password(self):
        for _ in range(3):
            self.login('ali', 'wrong')
        response = self.login('ali')
        self.assertContains(response, LOCKED)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(LOGIN_MAX_ATTEMPTS=3)
    def test_successful_login_resets_the_counter(self):
        for _ in range(2):
            self.login('ali', 'wrong')
        self.assertEqual(self.login('ali').status_code, 302)
        self.client.logout()
        for _ in range(2):
            self.login('ali', 'wrong')
        self.assertEqual(self.login('ali').status_code, 302)

    def test_next_redirect_only_to_local_urls(self):
        safe = self.login('ali', url=self.url + '?next=/website/orders/')
        self.assertEqual(safe['Location'], '/website/orders/')
        self.client.logout()
        unsafe = self.login('ali', url=self.url + '?next=https://evil.example/')
        self.assertEqual(unsafe['Location'], '/')

    def test_signed_in_user_is_redirected_away_from_login(self):
        self.client.login(username='ali', password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_login_page_links_to_password_reset(self):
        self.assertContains(self.client.get(self.url), reverse('account:password_reset'))


class PasswordResetTests(AuthTestCase):
    url = '/account/password/forgot/'
    link_re = re.compile(r'/account/password/reset/[^/\s]+/[^/\s]+/')

    def request_reset(self, identifier):
        return self.client.post(self.url, {'email': identifier})

    def test_link_is_sent_for_username_email_and_phone(self):
        for identifier in ['ali', 'ali@example.com', '09121112233']:
            mail.outbox.clear()
            response = self.request_reset(identifier)
            self.assertRedirects(response, reverse('account:password_reset_done'))
            self.assertEqual(len(mail.outbox), 1, identifier)
            self.assertEqual(mail.outbox[0].to, ['ali@example.com'])
            self.assertRegex(mail.outbox[0].body, self.link_re)

    def test_unknown_account_gets_same_response_and_no_mail(self):
        response = self.request_reset('ghost')
        self.assertRedirects(response, reverse('account:password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_user_without_email_gets_no_mail(self):
        User.objects.create_user('noemail', '', PASSWORD)
        self.request_reset('noemail')
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(PASSWORD_RESET_MAX_REQUESTS=2)
    def test_requests_are_rate_limited(self):
        self.request_reset('ali')
        self.request_reset('ali')
        response = self.request_reset('ali')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)

    def test_full_reset_flow(self):
        self.request_reset('ali')
        link = self.link_re.search(mail.outbox[0].body).group(0)
        landing = self.client.get(link, follow=True)
        self.assertEqual(landing.status_code, 200)
        set_url = landing.redirect_chain[-1][0]
        response = self.client.post(set_url, {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        self.assertRedirects(response, reverse('account:password_reset_complete'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertEqual(len(mail.outbox), 2)  # reset link + "password changed" notice
        # A used link must not work twice.
        self.assertContains(self.client.get(link, follow=True), 'نامعتبر')

    def test_reset_rejects_weak_password(self):
        self.request_reset('ali')
        link = self.link_re.search(mail.outbox[0].body).group(0)
        set_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        response = self.client.post(set_url, {'new_password1': '12345678', 'new_password2': '12345678'})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))


class PasswordChangeTests(AuthTestCase):
    url = '/account/password/change/'

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/account/login/', response['Location'])

    def test_wrong_old_password_is_rejected(self):
        self.client.login(username='ali', password=PASSWORD)
        response = self.client.post(self.url, {'old_password': 'nope', 'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_change_keeps_session_and_sends_notice(self):
        self.client.login(username='ali', password=PASSWORD)
        response = self.client.post(self.url, {'old_password': PASSWORD, 'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        self.assertRedirects(response, reverse('account:profile-update'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertEqual(self.client.get(reverse('account:profile-update')).status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ali@example.com'])

    def test_profile_page_links_to_password_change(self):
        self.client.login(username='ali', password=PASSWORD)
        self.assertContains(self.client.get(reverse('account:profile-update')), self.url)


class SignalTests(AuthTestCase):
    def test_exactly_one_profile_is_created_per_user(self):
        self.assertEqual(Profile.objects.filter(user=self.user).count(), 1)

    def test_saving_a_user_does_not_touch_the_profile_table(self):
        with CaptureQueriesContext(connection) as queries:
            self.user.save()
        self.assertFalse([q for q in queries.captured_queries if 'account_profile' in q['sql']])

    def test_password_changed_event_is_emitted(self):
        received = []

        def handler(sender, user, reason, **kwargs):
            received.append((user, reason))

        password_changed.connect(handler)
        self.addCleanup(password_changed.disconnect, handler)
        self.client.login(username='ali', password=PASSWORD)
        self.client.post('/account/password/change/', {'old_password': PASSWORD, 'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        self.assertEqual(received, [(self.user, 'change')])


class SignupTests(TestCase):
    url = '/account/signup/'

    def payload(self, **overrides):
        data = {'first_name': 'Sara', 'last_name': 'K', 'email': 'sara@example.com', 'phone_number': '+98 912 000 0000',
                'password': 'Zx9!kLm2#qWe', 'password2': 'Zx9!kLm2#qWe'}
        return {**data, **overrides}

    def test_weak_password_is_rejected(self):
        response = self.client.post(self.url, self.payload(password='12345678', password2='12345678'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='sara@example.com').exists())

    def test_signup_stores_normalised_phone_and_allows_phone_login(self):
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 302)
        self.assertEqual(User.objects.get(email='sara@example.com').profile.phone_number, '09120000000')
        self.client.logout()
        response = self.client.post('/account/login/', {'username': '09120000000', 'password': 'Zx9!kLm2#qWe'})
        self.assertEqual(response.status_code, 302)
