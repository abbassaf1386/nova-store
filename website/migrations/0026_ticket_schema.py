"""Ticket system, step 1/3: add the new columns and tables (schema only).

Split from the data step on purpose: on PostgreSQL, changing rows and then altering the same
table inside one transaction can fail with "pending trigger events".
"""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0025_contact_ticket_priority'),
    ]
    operations = [
        migrations.AddField(
            model_name='contactmessage', name='public_token',
            field=models.CharField(blank=True, editable=False, max_length=40, null=True,
                                   verbose_name='کد دسترسی عمومی'),
        ),
        migrations.AddField(
            model_name='contactmessage', name='assigned_to',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name='assigned_tickets', to=settings.AUTH_USER_MODEL,
                                    verbose_name='مسئول پیگیری'),
        ),
        migrations.CreateModel(
            name='TicketNote',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('body', models.TextField(max_length=4000, verbose_name='متن یادداشت')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')),
                ('author', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                             related_name='ticket_notes', to=settings.AUTH_USER_MODEL,
                                             verbose_name='نویسنده')),
                ('ticket', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notes',
                                             to='website.contactmessage', verbose_name='تیکت')),
            ],
            options={'verbose_name': 'یادداشت داخلی تیکت', 'verbose_name_plural': 'یادداشت‌های داخلی تیکت',
                     'ordering': ['created_at', 'id']},
        ),
        migrations.CreateModel(
            name='TicketEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('status', 'وضعیت'), ('priority', 'اولویت'), ('assignee', 'مسئول'),
                                                   ('reply', 'پاسخ پشتیبانی'), ('note', 'یادداشت داخلی')],
                                          max_length=10, verbose_name='نوع')),
                ('old_value', models.CharField(blank=True, max_length=80, verbose_name='مقدار قبلی')),
                ('new_value', models.CharField(blank=True, max_length=80, verbose_name='مقدار جدید')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان')),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                            related_name='ticket_events', to=settings.AUTH_USER_MODEL,
                                            verbose_name='انجام‌دهنده')),
                ('ticket', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='events',
                                             to='website.contactmessage', verbose_name='تیکت')),
            ],
            options={'verbose_name': 'رویداد تیکت', 'verbose_name_plural': 'رویدادهای تیکت',
                     'ordering': ['created_at', 'id']},
        ),
    ]
