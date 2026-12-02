from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("website", "0019_brandmodel_reference")]
    operations = [
        migrations.AddField(model_name="contactmessage", name="support_reply", field=models.TextField(blank=True, verbose_name="پاسخ قابل نمایش پشتیبانی")),
        migrations.AddField(model_name="contactmessage", name="replied_at", field=models.DateTimeField(blank=True, null=True, verbose_name="زمان پاسخ پشتیبانی")),
    ]
