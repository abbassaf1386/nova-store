from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [
        ('website', '0003_product_catalog_fields'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(model_name='product', name='is_editor_pick', field=models.BooleanField(default=False, verbose_name='انتخاب سردبیر')),
        migrations.AddField(model_name='product', name='featured_start', field=models.DateTimeField(blank=True, null=True, verbose_name='شروع نمایش پیشنهاد')),
        migrations.AddField(model_name='product', name='featured_end', field=models.DateTimeField(blank=True, null=True, verbose_name='پایان نمایش پیشنهاد')),
        migrations.AddConstraint(model_name='productvariant', constraint=models.UniqueConstraint(condition=~models.Q(sku=''), fields=('sku',), name='unique_variant_sku_nonempty')),
        migrations.CreateModel(name='BuyingQuestion', fields=[
            ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('subject', models.CharField(max_length=160, verbose_name='موضوع')),
            ('question', models.TextField(max_length=3000, verbose_name='پرسش')),
            ('answer', models.TextField(blank=True, max_length=5000, verbose_name='پاسخ پشتیبانی')),
            ('status', models.CharField(choices=[('pending', 'در انتظار پاسخ'), ('answered', 'پاسخ داده‌شده'), ('closed', 'بسته‌شده')], db_index=True, default='pending', max_length=12, verbose_name='وضعیت')),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('answered_at', models.DateTimeField(blank=True, null=True)),
            ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='buying_questions', to='website.product', verbose_name='محصول مرتبط')),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='buying_questions', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
        ], options={'verbose_name': 'پرسش راهنمای خرید', 'verbose_name_plural': 'پرسش‌های راهنمای خرید', 'ordering': ['-created_at']}),
        migrations.CreateModel(name='RestockNotification', fields=[
            ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('active', models.BooleanField(default=True, verbose_name='فعال')),
            ('notified_at', models.DateTimeField(blank=True, null=True)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='restock_notifications', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
            ('variant', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='restock_notifications', to='website.productvariant', verbose_name='تنوع')),
        ], options={'verbose_name': 'درخواست اطلاع موجودی', 'verbose_name_plural': 'درخواست‌های اطلاع موجودی'}),
        migrations.AddConstraint(model_name='restocknotification', constraint=models.UniqueConstraint(condition=models.Q(active=True), fields=('user', 'variant'), name='unique_active_restock_user_variant')),
    ]
