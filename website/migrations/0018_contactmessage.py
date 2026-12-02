from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0017_order_refunded_payment_status'),
    ]

    operations = [
        migrations.CreateModel(
            name='ContactMessage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, verbose_name='نام')),
                ('email', models.EmailField(blank=True, max_length=254, verbose_name='ایمیل')),
                ('phone', models.CharField(blank=True, max_length=16, verbose_name='شماره تماس')),
                ('topic', models.CharField(choices=[('order', 'پیگیری سفارش'), ('product', 'سؤال درباره محصول و سایز'), ('return', 'مرجوعی و تعویض'), ('payment', 'پرداخت و فاکتور'), ('other', 'سایر موارد')], default='other', max_length=20, verbose_name='موضوع')),
                ('order_number', models.CharField(blank=True, max_length=20, verbose_name='شماره سفارش')),
                ('message', models.TextField(max_length=2000, verbose_name='پیام')),
                ('status', models.CharField(choices=[('new', 'جدید'), ('answered', 'پاسخ داده شد'), ('closed', 'بسته شد')], default='new', max_length=10, verbose_name='وضعیت')),
                ('admin_note', models.TextField(blank=True, verbose_name='یادداشت داخلی')),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True, verbose_name='آی‌پی')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='contact_messages', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
            ],
            options={
                'verbose_name': 'پیام تماس',
                'verbose_name_plural': 'پیام‌های تماس',
                'ordering': ['-created_at', '-id'],
                'indexes': [models.Index(fields=['status', '-created_at'], name='contact_status_date_idx')],
            },
        ),
    ]
