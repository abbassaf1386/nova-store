import secrets
from decimal import Decimal

from django.db import models
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.core.validators import MinValueValidator

from .uploads import product_image_path, validate_image_upload


class Category(models.Model):
    name = models.CharField(max_length=255)

    class Meta:
        verbose_name = "دسته‌بندی"
        verbose_name_plural = "دسته‌بندی‌ها"

    def __str__(self):
        return self.name


class Product(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255, verbose_name="نام محصول")
    image = models.ImageField(upload_to=product_image_path, blank=True, validators=[validate_image_upload])
    external_image_url = models.URLField(max_length=1000, blank=True, verbose_name='نشانی تصویر واقعی محصول')
    @property
    def display_image_url(self):
        if self.external_image_url:
            return self.external_image_url
        try:
            return self.image.url if self.image else ''
        except (ValueError, AttributeError):
            return ''

    price = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(0)], verbose_name="قیمت")
    cost_price = models.DecimalField(max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)], verbose_name='بهای تمام‌شده')
    compare_price = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True, validators=[MinValueValidator(0)], verbose_name="قیمت قبل")
    brand = models.CharField(max_length=120, blank=True, verbose_name="برند")
    sku = models.CharField(max_length=80, blank=True, verbose_name="کد کالا")
    warranty = models.CharField(max_length=180, blank=True, verbose_name="گارانتی")
    # Shoe-store catalog attributes; optional so existing catalog rows remain valid.
    shoe_type = models.CharField(max_length=80, blank=True, verbose_name="نوع کفش")
    gender = models.CharField(max_length=20, blank=True, choices=[('men', 'مردانه'), ('women', 'زنانه'), ('unisex', 'یونیسکس'), ('kids', 'بچگانه')], verbose_name="مناسب برای")
    material = models.CharField(max_length=120, blank=True, verbose_name="جنس رویه")
    sole_material = models.CharField(max_length=120, blank=True, verbose_name="جنس زیره")
    closure_type = models.CharField(max_length=80, blank=True, verbose_name="نوع بسته‌شدن")
    fit_type = models.CharField(max_length=80, blank=True, verbose_name="قالب کفش")
    occasion = models.CharField(max_length=120, blank=True, verbose_name="مناسبت استفاده")
    care_instructions = models.CharField(max_length=255, blank=True, verbose_name="روش نگهداری")
    is_featured = models.BooleanField(default=False, verbose_name="پیشنهاد ویژه")
    is_editor_pick = models.BooleanField(default=False, verbose_name="انتخاب سردبیر")
    featured_start = models.DateTimeField(null=True, blank=True, verbose_name='شروع نمایش پیشنهاد')
    featured_end = models.DateTimeField(null=True, blank=True, verbose_name='پایان نمایش پیشنهاد')
    view_count = models.PositiveIntegerField(default=0, verbose_name="تعداد بازدید")
    sales_count = models.PositiveIntegerField(default=0, verbose_name="تعداد سفارش")
    specifications = models.JSONField(default=dict, blank=True, verbose_name="مشخصات فنی")
    descriptions = models.TextField(verbose_name="توضیحات")
    category = models.ManyToManyField(Category)
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    created_view = models.DateField(auto_now_add=True)
    update_view = models.DateField(auto_now=True)
    
    
    def get_absolute_url(self):
        return reverse("website:product", args=[self.id])

    def __str__(self):
        return self.name
    

    def approved_reviews(self):
        return self.review_set.filter(is_approved=True)

    def average_rating(self):
        value = self.approved_reviews().aggregate(avg=models.Avg('rating')).get('avg')
        return round(value, 1) if value is not None else 0

    class Meta:
        verbose_name = "محصول"
        verbose_name_plural = "محصولات"
        indexes = [
            models.Index(fields=['is_active', '-created_view'], name='prod_active_created_idx'),
            models.Index(fields=['is_active', '-sales_count'], name='prod_active_sales_idx'),
            models.Index(fields=['gender', 'shoe_type'], name='prod_gender_type_idx'),
        ]
    

class ProductImage(models.Model):
    """Additional product-gallery image; URLs must point to the exact model/color."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='gallery_images', verbose_name='محصول')
    image = models.ImageField(upload_to=product_image_path, blank=True, validators=[validate_image_upload], verbose_name='فایل تصویر')
    image_url = models.URLField(max_length=1000, blank=True, verbose_name='نشانی تصویر')
    alt_text = models.CharField(max_length=255, blank=True, verbose_name='متن جایگزین')
    color = models.CharField(max_length=80, blank=True, verbose_name='رنگ مرتبط')
    position = models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب نمایش')
    is_primary = models.BooleanField(default=False, verbose_name='تصویر اصلی')

    class Meta:
        ordering = ('-is_primary', 'position', 'id')
        verbose_name = 'تصویر گالری محصول'
        verbose_name_plural = 'تصاویر گالری محصولات'

    @property
    def display_url(self):
        if self.image_url:
            return self.image_url
        try:
            return self.image.url if self.image else ''
        except (ValueError, AttributeError):
            return ''

    def __str__(self):
        return f'{self.product.name} — تصویر {self.position + 1}'


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants', verbose_name='محصول')
    color = models.CharField(max_length=80, verbose_name='رنگ')
    size = models.CharField(max_length=30, verbose_name='سایز')
    stock = models.PositiveIntegerField(default=0, verbose_name='موجودی')
    price = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True, validators=[MinValueValidator(0)], verbose_name='قیمت این تنوع')
    sku = models.CharField(max_length=80, blank=True, verbose_name='کد تنوع')
    is_active = models.BooleanField(default=True, verbose_name='فعال')

    class Meta:
        verbose_name = 'تنوع محصول'
        verbose_name_plural = 'تنوع‌های محصول'
        constraints = [
            models.UniqueConstraint(fields=['product', 'color', 'size'], name='unique_product_color_size'),
            models.UniqueConstraint(fields=['sku'], condition=~models.Q(sku=''), name='unique_variant_sku_nonempty')
        ]
        indexes = [models.Index(fields=['product', 'is_active', 'stock'], name='variant_stock_idx')]

    def __str__(self):
        return f'{self.product.name} | {self.color} | {self.size}'

    @property
    def effective_price(self):
        return self.price if self.price is not None else self.product.price

class Order(models.Model):
    # SET_NULL: deleting an account must never delete the shop's accounting records.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='orders')
    customer_name = models.CharField(max_length=100,null=True)
    phone_number = models.CharField(max_length=15,null=True)
    shipping_address = models.TextField(null=True)
    ordered_at = models.DateTimeField(auto_now_add=True,null=True)
    STATUS_CHOICES = [
        ('pending', 'در انتظار بررسی'),
        ('processing', 'در حال پردازش'),
        ('shipped', 'تحویل به پست'),
        ('delivered', 'تحویل شده'),
        ('cancelled', 'لغو شده'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    PAYMENT_CHOICES = [('unpaid', 'پرداخت نشده'), ('paid', 'پرداخت موفق'), ('refunded', 'بازپرداخت‌شده')]
    payment_status = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='unpaid')
    tracking_code = models.CharField(max_length=80, blank=True)
    shipping_cost = models.DecimalField(max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)])
    shipping_city = models.CharField(max_length=100, blank=True, verbose_name='شهر مقصد')
    # Client-supplied key (API) so a retried request returns the same order instead of a duplicate.
    idempotency_key = models.CharField(max_length=64, blank=True, default='')
    # SHA-256 of the whole normalised request (customer, address, city, items). A replay with the same key must
    # carry the same fingerprint, otherwise it is a different request and is refused with 409.
    idempotency_fingerprint = models.CharField(max_length=64, blank=True, default='')

    @property
    def subtotal(self):
        """Sum of the line totals. Uses ``items.all()`` so a prefetch avoids an extra query."""
        return sum((item.line_total for item in self.items.all()), Decimal('0'))

    @property
    def total_amount(self):
        return self.subtotal + (self.shipping_cost or 0)

    def __str__(self):
        owner = self.user.username if self.user_id else 'مهمان'
        return f"Order #{self.id} by {owner}"

    class Meta:
        db_table = 'website_order'
        indexes = [
            models.Index(fields=['user', '-ordered_at'], name='order_user_date_idx'),
            models.Index(fields=['status', 'payment_status'], name='order_status_pay_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'idempotency_key'], condition=~models.Q(idempotency_key=''),
                name='order_user_idempotency_uniq'),
        ]

    
class OrderItem(models.Model):
    """Immutable product snapshot attached to a customer order."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='سفارش')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='order_items', verbose_name='محصول')
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True, related_name='order_items', verbose_name='تنوع')
    product_name = models.CharField(max_length=255, verbose_name='نام محصول هنگام خرید')
    sku = models.CharField(max_length=80, blank=True, verbose_name='کد کالا هنگام خرید')
    color = models.CharField(max_length=80, blank=True, verbose_name='رنگ هنگام خرید')
    size = models.CharField(max_length=30, blank=True, verbose_name='سایز هنگام خرید')
    quantity = models.PositiveIntegerField(default=1, verbose_name='تعداد')
    unit_price = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(0)], verbose_name='قیمت واحد هنگام خرید')
    unit_cost = models.DecimalField(max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)], verbose_name='بهای تمام‌شده هنگام خرید')

    class Meta:
        verbose_name = 'قلم سفارش'
        verbose_name_plural = 'اقلام سفارش'
        ordering = ['id']

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f'{self.product_name} × {self.quantity} (سفارش #{self.order_id})'


class Payment(models.Model):
    """One attempt to pay an order at an online gateway (see ``website/services/payments.py``)."""
    INITIATED, VERIFYING, PAID, FAILED, NEEDS_REFUND = 'initiated', 'verifying', 'paid', 'failed', 'needs_refund'
    STATUS_CHOICES = [
        (INITIATED, 'در انتظار پرداخت'), (VERIFYING, 'در حال تأیید'), (PAID, 'پرداخت موفق'),
        (FAILED, 'ناموفق'), (NEEDS_REFUND, 'نیازمند بازگشت وجه'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments', verbose_name='سفارش')
    gateway = models.CharField(max_length=20, verbose_name='درگاه')
    # The amount sent to the gateway is frozen here, so verification never trusts the callback URL.
    amount = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(0)], verbose_name='مبلغ (تومان)')
    authority = models.CharField(max_length=64, blank=True, verbose_name='شناسه درگاه')
    status = models.CharField(max_length=14, choices=STATUS_CHOICES, default=INITIATED, verbose_name='وضعیت')
    ref_id = models.CharField(max_length=64, blank=True, verbose_name='کد پیگیری بانکی')
    card_pan = models.CharField(max_length=32, blank=True, verbose_name='کارت پرداخت‌کننده')
    gateway_code = models.IntegerField(null=True, blank=True, verbose_name='کد پاسخ درگاه')
    message = models.CharField(max_length=255, blank=True, verbose_name='پیام درگاه')
    created_at = models.DateTimeField(auto_now_add=True)
    verifying_started_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'پرداخت'
        verbose_name_plural = 'پرداخت‌ها'
        indexes = [models.Index(fields=['order', 'status'], name='payment_order_status_idx')]
        constraints = [
            models.UniqueConstraint(fields=['gateway', 'authority'], condition=~models.Q(authority=''),
                                    name='payment_gateway_authority_uniq'),
        ]

    def __str__(self):
        return f'Payment #{self.pk} for order #{self.order_id} ({self.status})'


class WishlistItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    date_added = models.DateTimeField(auto_now_add=True)
    class Meta:
        unique_together = ('user', 'product')
        verbose_name = "آیتم لیست علاقه‌مندی"
        db_table = 'website_wishlistitem'
        verbose_name_plural = "آیتم‌های لیست علاقه‌مندی"

    def __str__(self):
        return f"{self.product.name} (برای {self.user.username})"


class RestockNotification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='restock_notifications', verbose_name='کاربر')
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name='restock_notifications', verbose_name='تنوع')
    created_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True, verbose_name='فعال')
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'variant'], condition=models.Q(active=True), name='unique_active_restock_user_variant')]
        verbose_name = 'درخواست اطلاع موجودی'
        verbose_name_plural = 'درخواست‌های اطلاع موجودی'

    def __str__(self):
        return f'{self.user} — {self.variant}'


class Notification(models.Model):
    """A message shown in the customer's own notification panel (bell icon in the header)."""
    KIND_RESTOCK = 'restock'
    KIND_ORDER = 'order'
    KIND_INFO = 'info'
    KIND_CHOICES = [(KIND_RESTOCK, 'موجود شدن کالا'), (KIND_ORDER, 'سفارش'), (KIND_INFO, 'اطلاعیه')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='nova_notifications', verbose_name='کاربر')
    kind = models.CharField(max_length=12, choices=KIND_CHOICES, default=KIND_INFO, verbose_name='نوع')
    title = models.CharField(max_length=160, verbose_name='عنوان')
    body = models.TextField(blank=True, verbose_name='متن')
    url = models.CharField(max_length=300, blank=True, verbose_name='پیوند')
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications', verbose_name='تنوع مرتبط')
    is_read = models.BooleanField(default=False, db_index=True, verbose_name='خوانده‌شده')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان')

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'اعلان'
        verbose_name_plural = 'اعلان‌ها'
        indexes = [models.Index(fields=['user', 'is_read', '-created_at'], name='notif_user_read_idx')]

    def __str__(self):
        return f'{self.user} — {self.title}'


class BusinessExpense(models.Model):
    CATEGORY_CHOICES = [('shipping', 'ارسال'), ('marketing', 'تبلیغات'), ('purchase', 'خرید کالا'), ('salary', 'حقوق'), ('other', 'سایر')]
    title = models.CharField(max_length=180, verbose_name='عنوان هزینه')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other', verbose_name='دسته')
    amount = models.DecimalField(max_digits=14, decimal_places=0, validators=[MinValueValidator(0)], verbose_name='مبلغ (تومان)')
    incurred_at = models.DateField(default=timezone.localdate, verbose_name='تاریخ هزینه')
    note = models.TextField(blank=True, verbose_name='توضیحات')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-incurred_at', '-id']
        verbose_name = 'هزینه کسب‌وکار'
        verbose_name_plural = 'هزینه‌های کسب‌وکار'
    def __str__(self): return f'{self.title} — {self.amount}'


class LoyaltyTransaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='nova_loyalty_transactions')
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name='loyalty_transactions')
    transaction_type = models.CharField(max_length=12, choices=[('earn', 'کسب امتیاز'), ('reversal', 'برگشت امتیاز')], default='earn')
    points = models.IntegerField(verbose_name='امتیاز')
    description = models.CharField(max_length=180, default='امتیاز خرید')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'تراکنش وفاداری'
        verbose_name_plural = 'تراکنش‌های وفاداری'
    def __str__(self): return f'{self.user} | {self.points} امتیاز'


class ReturnRequest(models.Model):
    STATUS_CHOICES = [('pending','در انتظار بررسی'),('approved','تأیید شده'),('rejected','رد شده'),('refunded','بازپرداخت انجام شد')]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='return_requests')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='nova_returns')
    reason = models.TextField(max_length=1500, verbose_name='دلیل درخواست')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='pending')
    admin_note = models.TextField(blank=True)
    refund_amount = models.DecimalField(max_digits=14, decimal_places=0, default=0, validators=[MinValueValidator(0)], verbose_name='مبلغ بازپرداخت (تومان)')
    inventory_restocked = models.BooleanField(default=False, verbose_name='موجودی برگشت داده شده')
    processed_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان رسیدگی')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'درخواست مرجوعی'
        verbose_name_plural = 'درخواست‌های مرجوعی'
    def __str__(self): return f'مرجوعی سفارش #{self.order_id}'


class ShippingRate(models.Model):
    ZONE_CHOICES = [('near', 'شهرهای نزدیک'), ('far', 'شهرهای دور')]
    city = models.CharField(max_length=100, unique=True, verbose_name='نام شهر')
    zone = models.CharField(max_length=8, choices=ZONE_CHOICES, default='far', verbose_name='منطقه ارسال')
    fee = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(0)], verbose_name='هزینه ارسال (تومان)')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['city']
        verbose_name = 'تعرفه ارسال شهر'
        verbose_name_plural = 'تعرفه‌های ارسال شهرها'
    def __str__(self): return f'{self.city} — {self.fee} تومان'


def make_ticket_token():
    """Unguessable capability token that lets a signed-out customer follow one support ticket."""
    return secrets.token_urlsafe(24)


class ContactMessage(models.Model):
    """A support request sent from the public contact page."""
    TOPIC_CHOICES = [
        ('order', 'پیگیری سفارش'),
        ('product', 'سؤال درباره محصول و سایز'),
        ('return', 'مرجوعی و تعویض'),
        ('payment', 'پرداخت و فاکتور'),
        ('other', 'سایر موارد'),
    ]
    STATUS_CHOICES = [('new', 'جدید'), ('answered', 'پاسخ داده شد'), ('closed', 'بسته شد')]
    PRIORITY_CHOICES = [('low', 'کم'), ('normal', 'عادی'), ('high', 'زیاد'), ('urgent', 'فوری')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name='contact_messages', verbose_name='کاربر')
    name = models.CharField(max_length=80, verbose_name='نام')
    email = models.EmailField(blank=True, verbose_name='ایمیل')
    phone = models.CharField(max_length=16, blank=True, verbose_name='شماره تماس')
    topic = models.CharField(max_length=20, choices=TOPIC_CHOICES, default='other', verbose_name='موضوع')
    order_number = models.CharField(max_length=20, blank=True, verbose_name='شماره سفارش')
    message = models.TextField(max_length=2000, verbose_name='پیام')
    replied_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان پاسخ پشتیبانی')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='new', verbose_name='وضعیت')
    priority = models.CharField(max_length=8, choices=PRIORITY_CHOICES, default='normal', db_index=True, verbose_name='اولویت')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='assigned_tickets', verbose_name='مسئول پیگیری')
    public_token = models.CharField(max_length=40, unique=True, default=make_ticket_token, editable=False,
                                    verbose_name='کد دسترسی عمومی')
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name='آی‌پی')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    class Meta:
        verbose_name = 'پیام تماس'
        verbose_name_plural = 'پیام‌های تماس'
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['status', '-created_at'], name='contact_status_date_idx')]

    def __str__(self):
        return f'{self.name} - {self.get_topic_display()}'

    @property
    def reference(self):
        return f'NVA-{self.pk:06d}'


class ContactReply(models.Model):
    """A single message in a persistent customer-support conversation."""
    SENDER_CHOICES = [('customer', 'مشتری'), ('support', 'پشتیبانی')]
    conversation = models.ForeignKey(ContactMessage, on_delete=models.CASCADE, related_name='replies', verbose_name='گفت‌وگو')
    sender_role = models.CharField(max_length=12, choices=SENDER_CHOICES, default='customer', verbose_name='فرستنده')
    body = models.TextField(max_length=4000, verbose_name='متن پیام')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ارسال')
    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = 'پیام گفت‌وگوی پشتیبانی'
        verbose_name_plural = 'پیام‌های گفت‌وگوی پشتیبانی'
        indexes = [models.Index(fields=['conversation', 'created_at'], name='contact_reply_thread_idx')]
    def __str__(self): return f'{self.get_sender_role_display()} · گفت‌وگوی #{self.conversation_id}'


class TicketNote(models.Model):
    """Internal staff note on a ticket. Never shown to customers; keeps its own author and time."""
    ticket = models.ForeignKey(ContactMessage, on_delete=models.CASCADE, related_name='notes', verbose_name='تیکت')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name='ticket_notes', verbose_name='نویسنده')
    body = models.TextField(max_length=4000, verbose_name='متن یادداشت')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = 'یادداشت داخلی تیکت'
        verbose_name_plural = 'یادداشت‌های داخلی تیکت'

    def __str__(self):
        return f'{self.ticket.reference} · یادداشت #{self.pk}'


class TicketEvent(models.Model):
    """Append-only audit trail: who changed status, priority or assignee, and when."""
    KIND_CHOICES = [('status', 'وضعیت'), ('priority', 'اولویت'), ('assignee', 'مسئول'),
                    ('reply', 'پاسخ پشتیبانی'), ('note', 'یادداشت داخلی')]
    ticket = models.ForeignKey(ContactMessage, on_delete=models.CASCADE, related_name='events', verbose_name='تیکت')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='ticket_events', verbose_name='انجام‌دهنده')
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, verbose_name='نوع')
    old_value = models.CharField(max_length=80, blank=True, verbose_name='مقدار قبلی')
    new_value = models.CharField(max_length=80, blank=True, verbose_name='مقدار جدید')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان')

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = 'رویداد تیکت'
        verbose_name_plural = 'رویدادهای تیکت'
