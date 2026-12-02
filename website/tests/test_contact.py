from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import ContactMessage


@override_settings(NOVA_SUPPORT_EMAIL='support@example.com', EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ContactPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('website:contact')
        self.payload = {'name': 'علی رضایی', 'phone': '۰۹۱۲۳۴۵۶۷۸۹', 'email': '', 'topic': 'order',
                        'order_number': '#1024', 'message': 'سفارش من هنوز ارسال نشده است.', 'website': ''}

    def test_page_renders_contact_details_and_form(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="message"')

    def test_valid_submission_is_stored_and_emailed(self):
        response = self.client.post(self.url, self.payload)
        entry = ContactMessage.objects.get()
        self.assertRedirects(response, reverse('website:contact_ticket', kwargs={'token': entry.public_token}))
        self.assertEqual(entry.phone, '09123456789')
        self.assertEqual(entry.order_number, '1024')
        self.assertEqual(entry.status, 'new')
        self.assertEqual(len(mail.outbox), 1)

    def test_needs_phone_or_email(self):
        response = self.client.post(self.url, self.payload | {'phone': '', 'email': ''})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ContactMessage.objects.exists())

    def test_invalid_phone_is_rejected(self):
        response = self.client.post(self.url, self.payload | {'phone': '12345'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ContactMessage.objects.exists())

    def test_honeypot_blocks_bots(self):
        self.client.post(self.url, self.payload | {'website': 'http://spam.example'})
        self.assertFalse(ContactMessage.objects.exists())

    @override_settings(NOVA_CONTACT_MAX_PER_HOUR=2)
    def test_rate_limit(self):
        for _ in range(4):
            self.client.post(self.url, self.payload)
        self.assertEqual(ContactMessage.objects.count(), 2)

    def test_old_info_contact_url_redirects(self):
        response = self.client.get(reverse('website:info', kwargs={'slug': 'contact'}))
        self.assertRedirects(response, self.url, status_code=301)

    def test_unknown_info_page_is_404(self):
        self.assertEqual(self.client.get(reverse('website:info', kwargs={'slug': 'no-such-page'})).status_code, 404)

    def test_about_page_renders(self):
        response = self.client.get(reverse('website:info', kwargs={'slug': 'about'}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'nova-about-hero')

    def test_customer_can_reply_to_open_conversation(self):
        from django.contrib.auth import get_user_model
        from ..models import ContactReply
        user = get_user_model().objects.create_user(username='customer', password='test-pass-123')
        entry = ContactMessage.objects.create(user=user, name='مشتری', topic='order', message='پیام اولیه')
        self.client.force_login(user)
        response = self.client.post(self.url, {'reply_to': entry.pk, 'reply_body': 'پیگیری دوباره'})
        self.assertRedirects(response, self.url)
        self.assertEqual(ContactReply.objects.filter(conversation=entry, sender_role='customer').count(), 1)
        entry.refresh_from_db()
        self.assertEqual(entry.status, 'new')

    def test_customer_cannot_reply_to_closed_conversation(self):
        from django.contrib.auth import get_user_model
        from ..models import ContactReply
        user = get_user_model().objects.create_user(username='closed-customer', password='test-pass-123')
        entry = ContactMessage.objects.create(user=user, name='مشتری', topic='order', message='پیام اولیه', status='closed')
        self.client.force_login(user)
        self.client.post(self.url, {'reply_to': entry.pk, 'reply_body': 'پیگیری دوباره'})
        self.assertFalse(ContactReply.objects.filter(conversation=entry, sender_role='customer').exists())
        entry.refresh_from_db()
        self.assertEqual(entry.status, 'closed')

    def test_support_page_shows_stable_ticket_reference(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username='ticket-owner', password='test-pass-123')
        entry = ContactMessage.objects.create(user=user, name='مشتری', topic='order', message='پیام اولیه')
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertContains(response, f'NVA-{entry.pk:06d}')
