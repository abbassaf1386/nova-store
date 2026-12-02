from django.db import migrations, models

import website.uploads


class Migration(migrations.Migration):
    dependencies = [
        ('account', '0007_profile_phone_number'),
        ('website', '0030_idempotency_fingerprint_payment_states'),
    ]

    operations = [
        migrations.AlterField(
            model_name='profile', name='image',
            field=models.ImageField(default='default_profile.png', upload_to=website.uploads.profile_image_path,
                                    validators=[website.uploads.validate_image_upload]),
        ),
    ]
