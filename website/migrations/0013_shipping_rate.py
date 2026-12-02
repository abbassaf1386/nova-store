from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('website', '0012_nova_commerce_upgrade')]
    operations = [migrations.CreateModel(name='ShippingRate', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('city', models.CharField(max_length=100, unique=True, verbose_name='نام شهر')),
        ('zone', models.CharField(choices=[('near','شهرهای نزدیک'),('far','شهرهای دور')], default='far', max_length=8, verbose_name='منطقه ارسال')),
        ('fee', models.DecimalField(decimal_places=0, max_digits=12, verbose_name='هزینه ارسال (تومان)')),
        ('is_active', models.BooleanField(default=True, verbose_name='فعال')),
        ('updated_at', models.DateTimeField(auto_now=True)),
    ], options={'verbose_name':'تعرفه ارسال شهر','verbose_name_plural':'تعرفه‌های ارسال شهرها','ordering':['city']})]
