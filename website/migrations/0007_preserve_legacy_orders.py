from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('website', '0006_catalog_order_indexes')]
    operations = [
        migrations.AlterField(
            model_name='order', name='product',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to='website.product'),
        ),
    ]
