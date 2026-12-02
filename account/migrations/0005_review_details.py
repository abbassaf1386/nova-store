from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('account', '0004_reviewvote')]
    operations = [
        migrations.AddField(model_name='review', name='positive_points', field=models.TextField(blank=True, verbose_name='نقاط قوت')),
        migrations.AddField(model_name='review', name='negative_points', field=models.TextField(blank=True, verbose_name='نقاط ضعف')),
        migrations.AddField(model_name='review', name='recommendation', field=models.CharField(choices=[('yes','پیشنهاد می‌کنم'),('no','پیشنهاد نمی‌کنم'),('maybe','مطمئن نیستم')], default='yes', max_length=20, verbose_name='پیشنهاد خرید')),
    ]
