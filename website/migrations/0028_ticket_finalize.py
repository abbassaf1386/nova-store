"""Ticket system, step 3/3: enforce the unique token and drop the duplicated text columns."""
from django.db import migrations, models

import website.models


class Migration(migrations.Migration):
    dependencies = [('website', '0027_ticket_data')]
    operations = [
        migrations.AlterField(
            model_name='contactmessage', name='public_token',
            field=models.CharField(default=website.models.make_ticket_token, editable=False, max_length=40,
                                   unique=True, verbose_name='کد دسترسی عمومی'),
        ),
        migrations.RemoveField(model_name='contactmessage', name='support_reply'),
        migrations.RemoveField(model_name='contactmessage', name='admin_note'),
    ]
