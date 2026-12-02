from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def classify_legacy_loyalty_rows(apps, schema_editor):
    LoyaltyTransaction = apps.get_model('website', 'LoyaltyTransaction')
    LoyaltyTransaction.objects.filter(points__lt=0).update(transaction_type='reversal')


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0014_return_refund_amount'),
    ]

    operations = [
        migrations.AlterField(
            model_name='loyaltytransaction', name='order',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='loyalty_transactions', to='website.order'),
        ),
        migrations.AddField(
            model_name='loyaltytransaction', name='transaction_type',
            field=models.CharField(choices=[('earn', 'کسب امتیاز'), ('reversal', 'برگشت امتیاز')], default='earn', max_length=12),
        ),
        migrations.RunPython(classify_legacy_loyalty_rows, migrations.RunPython.noop),
        migrations.AddField(
            model_name='returnrequest', name='inventory_restocked',
            field=models.BooleanField(default=False, verbose_name='موجودی برگشت داده شده'),
        ),
        migrations.AddField(
            model_name='returnrequest', name='processed_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='زمان رسیدگی'),
        ),
    ]
