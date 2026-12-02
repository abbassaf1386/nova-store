from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('website', '0024_clear_unverified_demo_photo_urls')]
    operations = [
        migrations.AddField(
            model_name='contactmessage',
            name='priority',
            field=models.CharField(
                choices=[('low', 'کم'), ('normal', 'عادی'), ('high', 'زیاد'), ('urgent', 'فوری')],
                db_index=True, default='normal', max_length=8, verbose_name='اولویت',
            ),
        ),
    ]
