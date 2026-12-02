"""Fill a development database with a small, clearly-labelled demo catalogue and customers.

Run once after ``migrate``:  ``python manage.py seed_nova_demo_data``  (development only, safe to repeat).
No product photos are invented: add real images from the owner dashboard (``/website/ops/products/``).
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from account.models import Review
from website.models import Category, Order, OrderItem, Product, ProductVariant, RestockNotification, WishlistItem

CATALOGUE = [
    # name, brand, gender, shoe type, category, price (Toman)
    ('کتانی رانینگ آریا', 'NOVA', 'men', 'کتانی', 'کتانی و رانینگ', 1850000),
    ('کتانی روزمره مهسا', 'NOVA', 'women', 'کتانی', 'کتانی و رانینگ', 1650000),
    ('کفش رسمی چرم کلاسیک', 'NOVA', 'men', 'کفش رسمی', 'کفش رسمی', 2950000),
    ('کفش مجلسی پاشنه‌دار', 'NOVA', 'women', 'کفش مجلسی', 'کفش رسمی', 2450000),
    ('بوت کوهنوردی البرز', 'NOVA', 'unisex', 'بوت', 'بوت و کوهنوردی', 3450000),
    ('نیم‌بوت زمستانی', 'NOVA', 'women', 'بوت', 'بوت و کوهنوردی', 2750000),
    ('صندل تابستانی', 'NOVA', 'unisex', 'صندل', 'صندل و دمپایی', 890000),
    ('کفش مدرسه کودک', 'NOVA', 'kids', 'کفش مدرسه', 'کفش بچگانه', 1190000),
]
COLORS = ['مشکی', 'سفید', 'سرمه‌ای']
SIZES = ['39', '40', '41', '42', '43']
REVIEWS = ['برای استفاده روزمره راحت بود.', 'کیفیت دوخت قابل قبول است.', 'سایز مطابق راهنما بود.',
           'وزن کفش سبک است.']


class Command(BaseCommand):
    help = 'Create demo products, customers, reviews and orders (development only).'

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Demo data is for development only (DJANGO_DEBUG=1).')
        # Reuse the curated active catalogue; never add demo SKUs that would
        # push the storefront beyond its requested 20 products.
        products = list(Product.objects.filter(is_active=True).order_by('id')[:8])
        if len(products) < 8:
            raise CommandError('ابتدا کاتالوگ ۲۰ محصول را با import_real_shoe_catalogue وارد کنید.')
        users = [self._user(i) for i in range(1, 13)]
        variants = list(ProductVariant.objects.filter(product__in=products, stock__gt=0).order_by('id'))
        for i, user in enumerate(users):
            Review.objects.get_or_create(
                product=products[i % len(products)], user=user,
                defaults={'rating': 3 + i % 3, 'comment': f'[نظر آزمایشی] {REVIEWS[i % len(REVIEWS)]}',
                          'recommendation': 'yes', 'is_approved': True})
            WishlistItem.objects.get_or_create(user=user, product=products[(i + 3) % len(products)])
            variant = variants[i * 7 % len(variants)]
            self._order(i, user, variant)
        sold_out = variants[0]
        RestockNotification.objects.get_or_create(user=users[0], variant=sold_out, defaults={'active': True})
        self.stdout.write(self.style.SUCCESS(
            f'{len(products)} products, {len(users)} demo customers, reviews and orders are ready. '
            'Create your owner account with: python manage.py createsuperuser'))

    def _product(self, number, row):
        name, brand, gender, shoe_type, category_name, price = row
        product, created = Product.objects.get_or_create(
            sku=f'NOVA-DEMO-{number:02d}',
            defaults={'name': name, 'brand': brand, 'gender': gender, 'shoe_type': shoe_type, 'price': price,
                      'cost_price': int(price * 0.6), 'descriptions': f'{name}؛ محصول نمونه برای نمایش فروشگاه.',
                      'is_featured': number <= 3})
        if created:
            product.category.add(Category.objects.get_or_create(name=category_name)[0])
            for color in COLORS:
                for size in SIZES:
                    ProductVariant.objects.create(product=product, color=color, size=size,
                                                  stock=(number + len(size) + len(color)) % 6 + 1)
        return product

    def _user(self, number):
        user, created = get_user_model().objects.get_or_create(
            username=f'nova_demo_user_{number:02d}',
            defaults={'first_name': 'کاربر', 'last_name': f'آزمایشی {number}',
                      'email': f'demo{number}@example.invalid'})
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        return user

    def _order(self, i, user, variant):
        product = variant.product
        order, created = Order.objects.get_or_create(
            tracking_code=f'NOVA-DEMO-ORDER-{i + 1:03d}',
            defaults={'user': user, 'customer_name': user.get_full_name(), 'phone_number': '09120000000',
                      'shipping_address': '[نشانی ساختگی؛ سفارش آزمایشی]', 'shipping_city': 'قم',
                      'status': ['pending', 'processing', 'shipped', 'delivered'][i % 4],
                      'payment_status': 'unpaid' if i % 4 == 0 else 'paid', 'shipping_cost': 45000})
        if created:
            OrderItem.objects.create(
                order=order, product=product, variant=variant, product_name=product.name, sku=product.sku,
                color=variant.color, size=variant.size, quantity=1, unit_price=variant.effective_price,
                unit_cost=product.cost_price)
