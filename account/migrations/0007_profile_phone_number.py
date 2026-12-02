from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("account", "0006_review_profile_indexes")]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="phone_number",
            field=models.CharField(blank=True, max_length=16, null=True, unique=True, verbose_name="شماره تلفن"),
        ),
    ]
