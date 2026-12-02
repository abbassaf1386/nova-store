from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("website", "0018_contactmessage")]

    operations = [
        migrations.CreateModel(
            name="BrandModel",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("brand", models.CharField(max_length=120, verbose_name="برند")),
                ("model_name", models.CharField(max_length=160, verbose_name="مدل")),
                ("category_name", models.CharField(blank=True, max_length=100, verbose_name="دسته‌بندی")),
                ("audience", models.CharField(blank=True, choices=[("men", "مردانه"), ("women", "زنانه"), ("unisex", "یونیسکس"), ("kids", "بچگانه")], max_length=20, verbose_name="مناسب برای")),
                ("official_url", models.URLField(blank=True, verbose_name="پیوند رسمی محصول")),
                ("is_verified", models.BooleanField(default=False, verbose_name="تأیید منبع رسمی")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"verbose_name": "مدل مرجع برند", "verbose_name_plural": "مدل‌های مرجع برند", "ordering": ("brand", "model_name")},
        ),
        migrations.AddConstraint(model_name="brandmodel", constraint=models.UniqueConstraint(fields=("brand", "model_name"), name="unique_brand_model_reference")),
        migrations.AddIndex(model_name="brandmodel", index=models.Index(fields=["brand", "model_name"], name="brand_model_ref_idx")),
    ]
