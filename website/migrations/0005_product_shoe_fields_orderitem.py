from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('website', '0004_order_status_and_pricing'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField('product', 'shoe_type', models.CharField(blank=True, max_length=80, verbose_name='نوع کفش')),
        migrations.AddField('product', 'gender', models.CharField(blank=True, choices=[('men', 'مردانه'), ('women', 'زنانه'), ('unisex', 'یونیسکس'), ('kids', 'بچگانه')], max_length=20, verbose_name='مناسب برای')),
        migrations.AddField('product', 'material', models.CharField(blank=True, max_length=120, verbose_name='جنس رویه')),
        migrations.AddField('product', 'sole_material', models.CharField(blank=True, max_length=120, verbose_name='جنس زیره')),
        migrations.AddField('product', 'closure_type', models.CharField(blank=True, max_length=80, verbose_name='نوع بسته‌شدن')),
        migrations.AddField('product', 'fit_type', models.CharField(blank=True, max_length=80, verbose_name='قالب کفش')),
        migrations.AddField('product', 'occasion', models.CharField(blank=True, max_length=120, verbose_name='مناسبت استفاده')),
        migrations.AddField('product', 'care_instructions', models.CharField(blank=True, max_length=255, verbose_name='روش نگهداری')),
        migrations.AddField('product', 'is_featured', models.BooleanField(default=False, verbose_name='پیشنهاد ویژه')),
        migrations.AddField('product', 'stock', models.PositiveIntegerField(default=0, verbose_name='موجودی محصول بدون تنوع')),
        migrations.AddField('product', 'track_stock', models.BooleanField(default=False, verbose_name='کنترل موجودی مستقیم')),
        migrations.AddField('product', 'view_count', models.PositiveIntegerField(default=0, verbose_name='تعداد بازدید')),
        migrations.AddField('product', 'sales_count', models.PositiveIntegerField(default=0, verbose_name='تعداد سفارش')),
        migrations.CreateModel(
            name='OrderItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('product_name', models.CharField(max_length=255, verbose_name='نام محصول هنگام خرید')),
                ('sku', models.CharField(blank=True, max_length=80, verbose_name='کد کالا هنگام خرید')),
                ('color', models.CharField(blank=True, max_length=80, verbose_name='رنگ هنگام خرید')),
                ('size', models.CharField(blank=True, max_length=30, verbose_name='سایز هنگام خرید')),
                ('quantity', models.PositiveIntegerField(default=1, verbose_name='تعداد')),
                ('unit_price', models.DecimalField(decimal_places=0, max_digits=12, verbose_name='قیمت واحد هنگام خرید')),
                ('order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='website.order', verbose_name='سفارش')),
                ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='order_items', to='website.product', verbose_name='محصول')),
                ('variant', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='order_items', to='website.productvariant', verbose_name='تنوع')),
            ],
            options={'verbose_name': 'قلم سفارش', 'verbose_name_plural': 'اقلام سفارش', 'ordering': ['id']},
        ),
    ]
