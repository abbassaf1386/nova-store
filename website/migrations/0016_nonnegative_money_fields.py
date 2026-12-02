import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('website', '0015_loyalty_ledger_and_return_workflow')]

    operations = [
        migrations.AlterField(
            model_name='product', name='price',
            field=models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(0)], verbose_name='قیمت'),
        ),
        migrations.AlterField(
            model_name='product', name='cost_price',
            field=models.DecimalField(decimal_places=0, default=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)], verbose_name='بهای تمام‌شده'),
        ),
        migrations.AlterField(
            model_name='product', name='compare_price',
            field=models.DecimalField(blank=True, decimal_places=0, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)], verbose_name='قیمت قبل'),
        ),
        migrations.AlterField(
            model_name='productvariant', name='price',
            field=models.DecimalField(blank=True, decimal_places=0, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)], verbose_name='قیمت این تنوع'),
        ),
        migrations.AlterField(
            model_name='order', name='shipping_cost',
            field=models.DecimalField(decimal_places=0, default=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)]),
        ),
        migrations.AlterField(
            model_name='order', name='unit_price',
            field=models.DecimalField(decimal_places=0, default=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)]),
        ),
        migrations.AlterField(
            model_name='orderitem', name='unit_price',
            field=models.DecimalField(decimal_places=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)], verbose_name='قیمت واحد هنگام خرید'),
        ),
        migrations.AlterField(
            model_name='orderitem', name='unit_cost',
            field=models.DecimalField(decimal_places=0, default=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)], verbose_name='بهای تمام‌شده هنگام خرید'),
        ),
        migrations.AlterField(
            model_name='businessexpense', name='amount',
            field=models.DecimalField(decimal_places=0, max_digits=14, validators=[django.core.validators.MinValueValidator(0)], verbose_name='مبلغ (تومان)'),
        ),
        migrations.AlterField(
            model_name='returnrequest', name='refund_amount',
            field=models.DecimalField(decimal_places=0, default=0, max_digits=14, validators=[django.core.validators.MinValueValidator(0)], verbose_name='مبلغ بازپرداخت (تومان)'),
        ),
        migrations.AlterField(
            model_name='shippingrate', name='fee',
            field=models.DecimalField(decimal_places=0, max_digits=12, validators=[django.core.validators.MinValueValidator(0)], verbose_name='هزینه ارسال (تومان)'),
        ),
    ]
