"""Cleanup and online payments.

* removes code paths nothing uses any more (the old buying-guide questions are replaced by support tickets): legacy single-product order columns, direct product stock,
  product tags, the gallery table and the brand reference catalogue;
* sets the Category verbose names (the class is now ``Category`` in models.py; migration state keeps the lowercase
  name, because Django cannot do a case-only RenameModel and no table change is needed);
* orders now survive the deletion of a customer account;
* prices are whole tomans everywhere;
* adds the ``Payment`` table.
"""

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("website", "0028_ticket_finalize"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveField(model_name="order", name="product"),
        migrations.RemoveField(model_name="order", name="variant"),
        migrations.RemoveField(model_name="order", name="quantity"),
        migrations.RemoveField(model_name="order", name="unit_price"),
        migrations.RemoveField(model_name="product", name="stock"),
        migrations.RemoveField(model_name="product", name="track_stock"),
        migrations.RemoveField(model_name="product", name="tags"),
        migrations.DeleteModel(name="BuyingQuestion"),
        migrations.DeleteModel(name="Tag"),
        migrations.DeleteModel(name="Product_image"),
        migrations.DeleteModel(name="BrandModel"),
        migrations.AlterModelOptions(
            name="category",
            options={
                "verbose_name": "دسته‌بندی",
                "verbose_name_plural": "دسته‌بندی‌ها",
            },
        ),
        migrations.AlterField(
            model_name="order",
            name="user",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="orders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="price",
            field=models.DecimalField(
                decimal_places=0,
                max_digits=12,
                validators=[django.core.validators.MinValueValidator(0)],
                verbose_name="قیمت",
            ),
        ),
        migrations.CreateModel(
            name="Payment",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("gateway", models.CharField(max_length=20, verbose_name="درگاه")),
                (
                    "amount",
                    models.DecimalField(
                        decimal_places=0,
                        max_digits=12,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="مبلغ (تومان)",
                    ),
                ),
                (
                    "authority",
                    models.CharField(
                        blank=True, max_length=64, verbose_name="شناسه درگاه"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("initiated", "در انتظار پرداخت"),
                            ("paid", "پرداخت موفق"),
                            ("failed", "ناموفق"),
                        ],
                        default="initiated",
                        max_length=12,
                        verbose_name="وضعیت",
                    ),
                ),
                (
                    "ref_id",
                    models.CharField(
                        blank=True, max_length=64, verbose_name="کد پیگیری بانکی"
                    ),
                ),
                (
                    "card_pan",
                    models.CharField(
                        blank=True, max_length=32, verbose_name="کارت پرداخت‌کننده"
                    ),
                ),
                (
                    "gateway_code",
                    models.IntegerField(
                        blank=True, null=True, verbose_name="کد پاسخ درگاه"
                    ),
                ),
                (
                    "message",
                    models.CharField(
                        blank=True, max_length=255, verbose_name="پیام درگاه"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="payments",
                        to="website.order",
                        verbose_name="سفارش",
                    ),
                ),
            ],
            options={
                "verbose_name": "پرداخت",
                "verbose_name_plural": "پرداخت‌ها",
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["order", "status"], name="payment_order_status_idx"
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("authority", ""), _negated=True),
                        fields=("gateway", "authority"),
                        name="payment_gateway_authority_uniq",
                    )
                ],
            },
        ),
    ]
