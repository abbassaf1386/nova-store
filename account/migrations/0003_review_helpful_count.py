from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('account', '0002_review_is_approved')]
    operations = [migrations.AddField(model_name='review', name='helpful_count', field=models.PositiveIntegerField(default=0, verbose_name='مفید'))]
