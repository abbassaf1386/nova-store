"""Province → city checkout selection and the chat-style support page."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from ..forms import CheckoutForm
from ..iran_geo import PROVINCE_CITIES, PROVINCES, city_in_province
from ..models import ContactMessage, ContactReply, Product, ProductVariant
from ..templatetags.iranian import chat_time

BASE = {'customer_name': 'Buyer', 'phone_number': '09123456789', 'shipping_address': 'خیابان اول'}


class IranGeoDataTests(SimpleTestCase):
    def test_all_31_provinces_have_unique_cities(self):
        self.assertEqual(len(PROVINCES), 31)
        for province, cities in PROVINCE_CITIES.items():
            self.assertTrue(cities, province)
            self.assertEqual(len(cities), len(set(cities)), f'duplicate city in {province}')

    def test_each_province_lists_its_own_capital_first(self):
        self.assertEqual(PROVINCE_CITIES['یزد'][0], 'یزد')
        self.assertEqual(PROVINCE_CITIES['قم'][0], 'قم')
        self.assertEqual(PROVINCE_CITIES['تهران'][0], 'تهران')

    def test_city_in_province(self):
        self.assertTrue(city_in_province('یزد', 'میبد'))
        self.assertFalse(city_in_province('یزد', 'تبریز'))
        self.assertFalse(city_in_province('ناشناس', 'یزد'))


class CheckoutCityValidationTests(SimpleTestCase):
    def test_city_must_belong_to_the_selected_province(self):
        form = CheckoutForm({**BASE, 'shipping_province': 'یزد', 'shipping_city': 'تبریز'})
        self.assertFalse(form.is_valid())
        self.assertIn('shipping_city', form.errors)

    def test_matching_city_is_accepted(self):
        form = CheckoutForm({**BASE, 'shipping_province': 'آذربایجان شرقی', 'shipping_city': 'تبریز'})
        self.assertTrue(form.is_valid(), form.errors)

    def test_web_checkout_marks_both_fields_required(self):
        form = CheckoutForm({**BASE})
        form.fields['shipping_province'].required = True
        form.fields['shipping_city'].required = True
        self.assertFalse(form.is_valid())
        self.assertIn('shipping_province', form.errors)
        self.assertIn('shipping_city', form.errors)

    def test_json_api_style_payload_without_province_still_validates(self):
        form = CheckoutForm({**BASE, 'shipping_city': 'Qom'})
        self.assertTrue(form.is_valid(), form.errors)

    def test_city_widget_is_a_select_without_javascript_fallback_options(self):
        html = str(CheckoutForm()['shipping_city'])
        self.assertIn('<select', html)
        self.assertIn('data-city-select', html)
        self.assertIn('<optgroup label="یزد">', html)


class CheckoutPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('buyer', 'b@example.com', 'Str0ng-Pass!234')
        product = Product.objects.create(name='Runner', price=Decimal('1000000'), descriptions='x')
        variant = ProductVariant.objects.create(product=product, color='black', size='42', stock=5)
        self.client.force_login(self.user)
        session = self.client.session
        session['cart'] = {'1': {'product_id': product.id, 'variant_id': variant.id, 'quantity': 1}}
        session.save()

    def test_checkout_ships_province_city_data_to_the_browser(self):
        response = self.client.get('/website/checkout/')
        self.assertContains(response, 'id="iran-geo-data"')
        self.assertContains(response, 'data-province-select')
        self.assertContains(response, 'js/geo-select.js')

    def test_wrong_city_for_province_is_rejected_server_side(self):
        token = self.client.get('/website/checkout/').context['checkout_token']
        response = self.client.post('/website/checkout/', {
            **BASE, 'shipping_province': 'قم', 'shipping_city': 'شیراز', 'checkout_token': token})
        self.assertEqual(response.status_code, 200)  # form re-rendered with an error, no order created
        self.assertContains(response, 'این شهر در استان انتخاب‌شده وجود ندارد')


class ChatTimeFilterTests(SimpleTestCase):
    def test_today_and_yesterday_labels_use_persian_digits(self):
        now = timezone.now()
        self.assertTrue(chat_time(now).startswith('امروز،'))
        self.assertTrue(chat_time(now - timedelta(days=1)).startswith('دیروز،'))
        self.assertNotRegex(chat_time(now), r'[0-9]')

    def test_empty_value(self):
        self.assertEqual(chat_time(None), '')


class SupportChatPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('website:contact')
        self.user = User.objects.create_user('chatter', 'c@example.com', 'Str0ng-Pass!234')
        self.client.force_login(self.user)

    def test_conversation_renders_as_customer_and_support_bubbles(self):
        entry = ContactMessage.objects.create(user=self.user, name='مشتری', topic='product', message='موجودی سایز ۴۲ هست؟')
        ContactReply.objects.create(conversation=entry, sender_role='support', body='بله موجود است.')
        response = self.client.get(self.url)
        self.assertContains(response, 'sp-msg customer')
        self.assertContains(response, 'sp-msg support')
        self.assertContains(response, 'پشتیبانی نوا')
        self.assertContains(response, 'بله موجود است.')
        self.assertContains(response, 'fa-check-double')  # the customer message was answered → seen

    def test_open_ticket_gets_a_reply_composer(self):
        entry = ContactMessage.objects.create(user=self.user, name='مشتری', topic='order', message='پیام اولیه من')
        response = self.client.get(self.url)
        self.assertContains(response, f'name="reply_to" value="{entry.pk}"')
        self.assertContains(response, 'name="reply_body"')

    def test_closed_ticket_gets_the_new_request_form_instead(self):
        ContactMessage.objects.create(user=self.user, name='مشتری', topic='order', message='پیام اولیه من', status='closed')
        response = self.client.get(self.url)
        self.assertNotContains(response, 'name="reply_to"')
        self.assertContains(response, 'name="message"')
        self.assertContains(response, 'sp-closed')

    def test_newest_conversations_are_shown_last(self):
        for i in range(3):
            ContactMessage.objects.create(user=self.user, name='مشتری', topic='other', message=f'پیام شماره {i} برای تست')
        response = self.client.get(self.url)
        refs = [m.pk for m in response.context['conversation']]
        self.assertEqual(refs, sorted(refs))
