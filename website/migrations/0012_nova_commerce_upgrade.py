import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0011_notification'),
    ]
    operations = [
        migrations.AddField(model_name='product', name='cost_price', field=models.DecimalField(decimal_places=0, default=0, max_digits=12, verbose_name='بهای تمام‌شده')),
        migrations.AddField(model_name='order', name='shipping_city', field=models.CharField(blank=True, max_length=100, verbose_name='شهر مقصد')),
        migrations.AddField(model_name='orderitem', name='unit_cost', field=models.DecimalField(decimal_places=0, default=0, max_digits=12, verbose_name='بهای تمام‌شده هنگام خرید')),
        migrations.CreateModel(name='BusinessExpense', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('title', models.CharField(max_length=180, verbose_name='عنوان هزینه')),
            ('category', models.CharField(choices=[('shipping','ارسال'),('marketing','تبلیغات'),('purchase','خرید کالا'),('salary','حقوق'),('other','سایر')], default='other', max_length=20, verbose_name='دسته')),
            ('amount', models.DecimalField(decimal_places=0, max_digits=14, verbose_name='مبلغ (تومان)')),
            ('incurred_at', models.DateField(default=django.utils.timezone.localdate, verbose_name='تاریخ هزینه')),
            ('note', models.TextField(blank=True, verbose_name='توضیحات')),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={'verbose_name':'هزینه کسب‌وکار','verbose_name_plural':'هزینه‌های کسب‌وکار','ordering':['-incurred_at','-id']}),
        migrations.CreateModel(name='LoyaltyTransaction', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('points', models.IntegerField(verbose_name='امتیاز')),
            ('description', models.CharField(default='امتیاز خرید', max_length=180)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('order', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='loyalty_transaction', to='website.order')),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='nova_loyalty_transactions', to=settings.AUTH_USER_MODEL)),
        ], options={'verbose_name':'تراکنش وفاداری','verbose_name_plural':'تراکنش‌های وفاداری','ordering':['-created_at']}),
        migrations.CreateModel(name='ReturnRequest', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('reason', models.TextField(max_length=1500, verbose_name='دلیل درخواست')),
            ('status', models.CharField(choices=[('pending','در انتظار بررسی'),('approved','تأیید شده'),('rejected','رد شده'),('refunded','بازپرداخت انجام شد')], default='pending', max_length=12)),
            ('admin_note', models.TextField(blank=True)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='return_requests', to='website.order')),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='nova_returns', to=settings.AUTH_USER_MODEL)),
        ], options={'verbose_name':'درخواست مرجوعی','verbose_name_plural':'درخواست‌های مرجوعی','ordering':['-created_at']}),
    ]
