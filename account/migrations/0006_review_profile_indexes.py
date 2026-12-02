from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('account', '0005_review_details'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='review',
            index=models.Index(fields=['user', '-created_at'], name='review_user_date_idx'),
        ),
        migrations.AddIndex(
            model_name='review',
            index=models.Index(fields=['product', 'is_approved', '-created_at'], name='review_product_pub_idx'),
        ),
    ]
