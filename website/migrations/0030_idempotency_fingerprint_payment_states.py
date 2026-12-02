"""Idempotency fingerprint, safer payment states, and validated product uploads.

* ``Order.idempotency_fingerprint``: hash of the whole request, so a retry with the same key but a different
  address / customer is refused (older orders keep an empty fingerprint and are compared by items only);
* ``Payment`` gets the ``verifying`` (claimed by one callback) and ``needs_refund`` (money taken for an order
  that could no longer be paid) states and the time the claim was made;
* product photos get the shared upload validator and random file names.
"""
from django.db import migrations, models

import website.uploads


class Migration(migrations.Migration):
    dependencies = [('website', '0029_cleanup_and_payments')]

    operations = [
        migrations.AddField(
            model_name='order', name='idempotency_fingerprint',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='payment', name='verifying_started_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='payment', name='status',
            field=models.CharField(
                choices=[('initiated', 'در انتظار پرداخت'), ('verifying', 'در حال تأیید'), ('paid', 'پرداخت موفق'),
                         ('failed', 'ناموفق'), ('needs_refund', 'نیازمند بازگشت وجه')],
                default='initiated', max_length=14, verbose_name='وضعیت'),
        ),
        migrations.AlterField(
            model_name='product', name='image',
            field=models.ImageField(blank=True, upload_to=website.uploads.product_image_path,
                                    validators=[website.uploads.validate_image_upload]),
        ),
    ]
