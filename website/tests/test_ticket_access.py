from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from account.services.throttle import client_ip

from ..models import ContactMessage, ContactReply


class ClientIpTests(TestCase):
    def request(self, forwarded=None, remote='10.0.0.2'):
        extra = {'REMOTE_ADDR': remote}
        if forwarded is not None:
            extra['HTTP_X_FORWARDED_FOR'] = forwarded
        return RequestFactory().get('/', **extra)

    def test_untrusted_by_default_ignores_forwarded_header(self):
        self.assertEqual(client_ip(self.request('1.2.3.4')), '10.0.0.2')

    @override_settings(NOVA_TRUSTED_PROXY_COUNT=1)
    def test_one_trusted_proxy_uses_last_entry_and_ignores_spoofed_prefix(self):
        self.assertEqual(client_ip(self.request('6.6.6.6, 203.0.113.9')), '203.0.113.9')

    @override_settings(NOVA_TRUSTED_PROXY_COUNT=2)
    def test_two_trusted_proxies_use_second_from_end(self):
        self.assertEqual(client_ip(self.request('6.6.6.6, 203.0.113.9, 10.0.0.1')), '203.0.113.9')

    @override_settings(NOVA_TRUSTED_PROXY_COUNT=1)
    def test_garbage_or_missing_header_falls_back_to_remote_addr(self):
        self.assertEqual(client_ip(self.request('not-an-ip')), '10.0.0.2')
        self.assertEqual(client_ip(self.request(None)), '10.0.0.2')

    @override_settings(NOVA_TRUSTED_PROXY_COUNT=1, NOVA_CONTACT_MAX_PER_HOUR=1)
    def test_different_visitors_behind_one_proxy_do_not_share_the_contact_limit(self):
        cache.clear()
        url = reverse('website:contact')
        payload = {'name': 'علی رضایی', 'phone': '09123456789', 'email': '', 'topic': 'order',
                   'order_number': '', 'message': 'سفارش من هنوز ارسال نشده است.', 'website': ''}
        self.client.post(url, payload, HTTP_X_FORWARDED_FOR='203.0.113.1')
        self.client.post(url, payload, HTTP_X_FORWARDED_FOR='203.0.113.2')
        self.assertEqual(ContactMessage.objects.count(), 2)
        self.client.post(url, payload, HTTP_X_FORWARDED_FOR='203.0.113.1')
        self.assertEqual(ContactMessage.objects.count(), 2)


class AnonymousTicketTests(TestCase):
    def setUp(self):
        cache.clear()
        self.payload = {'name': 'علی رضایی', 'phone': '09123456789', 'email': '', 'topic': 'order',
                        'order_number': '', 'message': 'سفارش من هنوز ارسال نشده است.', 'website': ''}

    def submit(self):
        self.client.post(reverse('website:contact'), self.payload)
        return ContactMessage.objects.get()

    def test_token_is_unique_and_long(self):
        first = self.submit()
        second = ContactMessage.objects.create(name='دیگری', message='پیام دیگر برای تست', phone='09120000000')
        self.assertNotEqual(first.public_token, second.public_token)
        self.assertGreaterEqual(len(first.public_token), 30)

    def test_anonymous_customer_can_open_and_reply_through_private_link(self):
        entry = self.submit()
        url = reverse('website:contact_ticket', kwargs={'token': entry.public_token})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, entry.reference)
        self.assertEqual(response['Referrer-Policy'], 'no-referrer')
        self.client.post(url, {'reply_body': 'لطفاً پیگیری کنید'})
        self.assertTrue(ContactReply.objects.filter(conversation=entry, sender_role='customer').exists())

    def test_wrong_token_is_404(self):
        self.assertEqual(self.client.get(reverse('website:contact_ticket', kwargs={'token': 'nope'})).status_code, 404)

    def test_private_link_does_not_show_other_tickets(self):
        entry = self.submit()
        other = ContactMessage.objects.create(name='دیگری', message='پیام محرمانهٔ دیگری', phone='09120000000')
        response = self.client.get(reverse('website:contact_ticket', kwargs={'token': entry.public_token}))
        self.assertNotContains(response, other.message)

    @override_settings(NOVA_CONTACT_REPLY_MAX_PER_HOUR=2)
    def test_reply_flood_is_limited_per_ticket(self):
        entry = self.submit()
        url = reverse('website:contact_ticket', kwargs={'token': entry.public_token})
        for index in range(5):
            self.client.post(url, {'reply_body': f'پیام شماره {index}'})
        self.assertEqual(ContactReply.objects.filter(conversation=entry).count(), 2)

    def test_closed_ticket_rejects_replies_via_link(self):
        entry = self.submit()
        ContactMessage.objects.filter(pk=entry.pk).update(status='closed')
        self.client.post(reverse('website:contact_ticket', kwargs={'token': entry.public_token}), {'reply_body': 'سلام دوباره'})
        self.assertFalse(ContactReply.objects.filter(conversation=entry).exists())
