from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('website', '0005_product_shoe_fields_orderitem')]
    operations = [
        migrations.AddIndex(model_name='product', index=models.Index(fields=['is_active', '-created_view'], name='prod_active_created_idx')),
        migrations.AddIndex(model_name='product', index=models.Index(fields=['is_active', '-sales_count'], name='prod_active_sales_idx')),
        migrations.AddIndex(model_name='product', index=models.Index(fields=['gender', 'shoe_type'], name='prod_gender_type_idx')),
        migrations.AddIndex(model_name='order', index=models.Index(fields=['user', '-ordered_at'], name='order_user_date_idx')),
        migrations.AddIndex(model_name='order', index=models.Index(fields=['status', 'payment_status'], name='order_status_pay_idx')),
        migrations.AddIndex(model_name='productvariant', index=models.Index(fields=['product', 'is_active', 'stock'], name='variant_stock_idx')),
    ]
