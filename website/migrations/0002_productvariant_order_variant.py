from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('website', '0001_initial')]
    operations = [
        migrations.CreateModel(
            name='ProductVariant',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('color', models.CharField(max_length=80, verbose_name='رنگ')),
                ('size', models.CharField(max_length=30, verbose_name='سایز')),
                ('stock', models.PositiveIntegerField(default=0, verbose_name='موجودی')),
                ('price', models.DecimalField(blank=True, decimal_places=0, max_digits=12, null=True, verbose_name='قیمت این تنوع')),
                ('sku', models.CharField(blank=True, max_length=80, verbose_name='کد تنوع')),
                ('is_active', models.BooleanField(default=True, verbose_name='فعال')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='variants', to='website.product', verbose_name='محصول')),
            ],
            options={'verbose_name':'تنوع محصول','verbose_name_plural':'تنوع‌های محصول'},
        ),
        migrations.AddConstraint(
            model_name='productvariant',
            constraint=models.UniqueConstraint(fields=('product','color','size'), name='unique_product_color_size'),
        ),
        migrations.AddField(
            model_name='order',
            name='variant',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='orders', to='website.productvariant', verbose_name='تنوع انتخابی'),
        ),
    ]
