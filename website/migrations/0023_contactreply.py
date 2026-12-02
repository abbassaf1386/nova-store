from django.db import migrations, models
import django.db.models.deletion

def migrate_legacy_replies(apps, schema_editor):
    ContactMessage = apps.get_model('website', 'ContactMessage')
    ContactReply = apps.get_model('website', 'ContactReply')
    alias = schema_editor.connection.alias
    for item in ContactMessage.objects.using(alias).exclude(support_reply='').iterator():
        ContactReply.objects.using(alias).get_or_create(conversation_id=item.pk, sender_role='support', body=item.support_reply, defaults={})

class Migration(migrations.Migration):
    dependencies = [('website', '0022_seed_real_product_photo_urls')]
    operations = [migrations.CreateModel(
        name='ContactReply',
        fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('sender_role', models.CharField(choices=[('customer', 'مشتری'), ('support', 'پشتیبانی')], default='customer', max_length=12, verbose_name='فرستنده')),
            ('body', models.TextField(max_length=4000, verbose_name='متن پیام')),
            ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='زمان ارسال')),
            ('conversation', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='replies', to='website.contactmessage', verbose_name='گفت‌وگو')),
        ],
        options={'verbose_name': 'پیام گفت‌وگوی پشتیبانی', 'verbose_name_plural': 'پیام‌های گفت‌وگوی پشتیبانی', 'ordering': ['created_at', 'id']},
    ), migrations.AddIndex(model_name='contactreply', index=models.Index(fields=['conversation', 'created_at'], name='contact_reply_thread_idx')), migrations.RunPython(migrate_legacy_replies, migrations.RunPython.noop)]
