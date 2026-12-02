from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('website', '0016_nonnegative_money_fields')]

    operations = [
        migrations.AlterField(
            model_name='order', name='payment_status',
            field=models.CharField(choices=[('unpaid', 'پرداخت نشده'), ('paid', 'پرداخت موفق'), ('refunded', 'بازپرداخت‌شده')], default='unpaid', max_length=20),
        ),
    ]
