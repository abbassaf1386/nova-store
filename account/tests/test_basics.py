from django.test import TestCase
from decimal import Decimal
from django.contrib.auth.models import User
from website.models import Product, ProductVariant

# Create your tests here.


class ProfileReviewHistoryTests(TestCase):
    def setUp(self):
        from ..models import Review
        self.user = User.objects.create_user(username='reviewer', password='test-password-123')
        self.other_user = User.objects.create_user(username='someone-else', password='test-password-123')
        self.product = Product.objects.create(name='کفش روزمره', price=Decimal('900000'), descriptions='محصول آزمایشی')
        self.other_product = Product.objects.create(name='کفش تمرین', price=Decimal('1100000'), descriptions='محصول دوم')
        Review.objects.create(user=self.user, product=self.product, rating=5, comment='راحت و سبک', is_approved=True)
        Review.objects.create(user=self.user, product=self.other_product, rating=4, comment='کیفیت خوب', is_approved=False)
        Review.objects.create(user=self.other_user, product=self.product, rating=1, comment='نظر کاربر دیگر', is_approved=True)

    def test_profile_shows_only_signed_in_users_reviews_and_products(self):
        self.client.login(username='reviewer', password='test-password-123')
        response = self.client.get(f'/account/profile/{self.user.username}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'نظرات من')
        self.assertContains(response, 'کفش روزمره')
        self.assertContains(response, 'کفش تمرین')
        self.assertNotContains(response, 'نظر کاربر دیگر')
        self.assertContains(response, 'در انتظار بررسی')

    def test_profile_does_not_expose_another_users_review_history(self):
        self.client.login(username='someone-else', password='test-password-123')
        response = self.client.get(f'/account/profile/{self.user.username}/')
        self.assertEqual(response.status_code, 404)

    def test_product_variant_requires_real_color_size_combination(self):
        variant = ProductVariant.objects.create(product=self.product, color='مشکی', size='42', stock=2)
        missing = self.client.post(f'/website/cart/add/{self.product.id}/', {'variant_id': '', 'quantity': 1})
        self.assertEqual(missing.status_code, 400)
        response = self.client.post(f'/website/cart/add/{self.product.id}/', {'variant_id': variant.id, 'quantity': 1})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        invalid = self.client.post(f'/website/cart/add/{self.product.id}/', {'variant_id': '999999', 'quantity': 1})
        self.assertEqual(invalid.status_code, 400)


class JalaliProfileDateTests(TestCase):
    def test_jalali_birth_date_is_stored_as_gregorian_date(self):
        from ..forms import ProfileUpdateForm
        from datetime import date
        user = User.objects.create_user(username='jalali-user', password='test-password-123')
        form = ProfileUpdateForm(data={'bio': '', 'location': '', 'birth_date': '۱۴۰۳/۰۱/۰۱'}, instance=user.profile)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['birth_date'], date(2024, 3, 20))

    def test_invalid_jalali_date_is_rejected(self):
        from ..forms import ProfileUpdateForm
        user = User.objects.create_user(username='invalid-jalali-user', password='test-password-123')
        form = ProfileUpdateForm(data={'bio': '', 'location': '', 'birth_date': '۱۴۰۳/۱۳/۴۰'}, instance=user.profile)
        self.assertFalse(form.is_valid())
        self.assertIn('birth_date', form.errors)
