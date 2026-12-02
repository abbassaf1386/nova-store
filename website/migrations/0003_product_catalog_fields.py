from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('website', '0002_productvariant_order_variant')]
    operations = [
        migrations.AddField(model_name='product', name='brand', field=models.CharField(blank=True, max_length=120, verbose_name='برند')),
        migrations.AddField(model_name='product', name='compare_price', field=models.DecimalField(blank=True, decimal_places=0, max_digits=12, null=True, verbose_name='قیمت قبل')),
        migrations.AddField(model_name='product', name='sku', field=models.CharField(blank=True, max_length=80, verbose_name='کد کالا')),
        migrations.AddField(model_name='product', name='warranty', field=models.CharField(blank=True, max_length=180, verbose_name='گارانتی')),
        migrations.AddField(model_name='product', name='specifications', field=models.JSONField(blank=True, default=dict, verbose_name='مشخصات فنی')),
    ]
