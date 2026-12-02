from django.db import migrations, models
import django.db.models.deletion
import website.uploads


class Migration(migrations.Migration):
    dependencies = [('website', '0030_idempotency_fingerprint_payment_states')]

    operations = [
        migrations.CreateModel(
            name='ProductImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.ImageField(blank=True, upload_to=website.uploads.product_image_path, validators=[website.uploads.validate_image_upload], verbose_name='فایل تصویر')),
                ('image_url', models.URLField(blank=True, max_length=1000, verbose_name='نشانی تصویر')),
                ('alt_text', models.CharField(blank=True, max_length=255, verbose_name='متن جایگزین')),
                ('color', models.CharField(blank=True, max_length=80, verbose_name='رنگ مرتبط')),
                ('position', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب نمایش')),
                ('is_primary', models.BooleanField(default=False, verbose_name='تصویر اصلی')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='gallery_images', to='website.product', verbose_name='محصول')),
            ],
            options={'verbose_name': 'تصویر گالری محصول', 'verbose_name_plural': 'تصاویر گالری محصولات', 'ordering': ('-is_primary', 'position', 'id')},
        ),
    ]
