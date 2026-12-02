from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('website', '0013_shipping_rate')]
    operations = [migrations.AddField(model_name='returnrequest', name='refund_amount', field=models.DecimalField(decimal_places=0, default=0, max_digits=14, verbose_name='مبلغ بازپرداخت (تومان)'))]
