from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('website', '0003_product_catalog_fields')]
    operations = [
        migrations.AddField(model_name='order', name='status', field=models.CharField(choices=[('pending','در انتظار بررسی'),('processing','در حال پردازش'),('shipped','تحویل به پست'),('delivered','تحویل شده'),('cancelled','لغو شده')], default='pending', max_length=20)),
        migrations.AddField(model_name='order', name='payment_status', field=models.CharField(choices=[('unpaid','پرداخت نشده'),('paid','پرداخت موفق')], default='unpaid', max_length=20)),
        migrations.AddField(model_name='order', name='tracking_code', field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='order', name='shipping_cost', field=models.DecimalField(decimal_places=0, default=0, max_digits=12)),
        migrations.AddField(model_name='order', name='unit_price', field=models.DecimalField(decimal_places=0, default=0, max_digits=12)),
    ]
