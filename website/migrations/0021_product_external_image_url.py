from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("website", "0020_contactmessage_support_reply")]
    operations = [migrations.AddField(
        model_name="product",
        name="external_image_url",
        field=models.URLField(blank=True, max_length=1000, verbose_name="نشانی تصویر واقعی محصول"),
    )]
