from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0010_order_idempotency_key'),
    ]

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('restock', 'موجود شدن کالا'), ('order', 'سفارش'), ('info', 'اطلاعیه')], default='info', max_length=12, verbose_name='نوع')),
                ('title', models.CharField(max_length=160, verbose_name='عنوان')),
                ('body', models.TextField(blank=True, verbose_name='متن')),
                ('url', models.CharField(blank=True, max_length=300, verbose_name='پیوند')),
                ('is_read', models.BooleanField(db_index=True, default=False, verbose_name='خوانده\u200cشده')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='nova_notifications', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
                ('variant', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='notifications', to='website.productvariant', verbose_name='تنوع مرتبط')),
            ],
            options={
                'verbose_name': 'اعلان',
                'verbose_name_plural': 'اعلان\u200cها',
                'ordering': ['-created_at', '-id'],
                'indexes': [models.Index(fields=['user', 'is_read', '-created_at'], name='notif_user_read_idx')],
            },
        ),
    ]
