from django.db import migrations


class Migration(migrations.Migration):
    """Historical step, intentionally empty: remote product photos are no longer used (see 0024 and 0032)."""

    dependencies = [('website', '0021_product_external_image_url')]
    operations = []
