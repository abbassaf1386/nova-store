"""Install the curated NOVA 20-product catalogue with local images and variants.

Run after migrations:
    python manage.py import_real_shoe_catalogue

This command leaves historical products/orders in the database but deactivates
all older products, so exactly these 20 models remain visible in the storefront.
The included photos are original illustrative catalog visuals, not manufacturer
photos or proof of brand authenticity. Prices are sample Toman values.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from website.models import Category, Product, ProductImage, ProductVariant

CATALOGUE = [('کفش روزمره مدل Court Low', 'Nike', 'unisex', 'کتانی روزمره', 'کتانی و رانینگ', 6450000, 'چرم مصنوعی', 'لاستیکی', 'بندی', 'روزمره', 1, ['سفید', 'مشکی', 'طوسی', 'کرم'], ['38', '39', '40', '41', '42', '43', '44', '45']), ('کتانی مدل Retro Court', 'Adidas', 'unisex', 'کتانی روزمره', 'کتانی و رانینگ', 6950000, 'چرم و پارچه', 'لاستیکی', 'بندی', 'روزمره', 2, ['مشکی-سفید', 'سفید', 'سرمه\u200cای', 'طوسی'], ['37', '38', '39', '40', '41', '42', '43', '44', '45']), ('کتانی جیر مدل Suede Daily', 'Puma', 'unisex', 'کتانی روزمره', 'کتانی و رانینگ', 5850000, 'جیر', 'لاستیکی', 'بندی', 'روزمره', 3, ['کرم', 'قهوه\u200cای', 'مشکی', 'زرشکی'], ['37', '38', '39', '40', '41', '42', '43', '44']), ('کفش رانینگ مدل Active Runner', 'New Balance', 'unisex', 'رانینگ', 'کتانی و رانینگ', 7850000, 'مش مهندسی\u200cشده', 'فوم و لاستیک', 'بندی', 'دویدن و پیاده\u200cروی', 4, ['مشکی', 'طوسی', 'سرمه\u200cای', 'آبی'], ['39', '40', '41', '42', '43', '44', '45']), ('کفش ورزشی مدل Daily Run', 'ASICS', 'unisex', 'رانینگ', 'کتانی و رانینگ', 8250000, 'مش تنفسی', 'فوم', 'بندی', 'تمرین و دویدن', 5, ['سرمه\u200cای', 'مشکی', 'سفید', 'طوسی'], ['38', '39', '40', '41', '42', '43', '44', '45']), ('کفش پیاده\u200cروی مدل Comfort Walk', 'New Balance', 'unisex', 'پیاده\u200cروی', 'پیاده\u200cروی و راحتی', 7450000, 'مش و مواد مصنوعی', 'فوم', 'بندی', 'پیاده\u200cروی روزانه', 6, ['طوسی', 'سفید', 'مشکی', 'کرم'], ['37', '38', '39', '40', '41', '42', '43', '44', '45']), ('کفش رسمی مردانه مدل Oxford Classic', 'Clarks', 'men', 'کفش رسمی', 'کفش رسمی', 8950000, 'چرم مصنوعی', 'لاستیکی', 'بندی', 'اداری و رسمی', 7, ['مشکی', 'قهوه\u200cای', 'عسلی'], ['40', '41', '42', '43', '44', '45']), ('کالج چرمی مدل Urban Loafer', 'Clarks', 'men', 'کالج', 'کفش رسمی', 8250000, 'چرم', 'لاستیکی', 'بدون بند', 'روزمره و اداری', 8, ['قهوه\u200cای', 'مشکی', 'عسلی'], ['39', '40', '41', '42', '43', '44', '45']), ('کفش تخت زنانه مدل Soft Flat', 'ALDO', 'women', 'کفش تخت', 'کفش زنانه', 5250000, 'چرم مصنوعی', 'لاستیکی', 'ساده', 'روزمره و مهمانی', 9, ['زرشکی', 'مشکی', 'کرم', 'صورتی'], ['36', '37', '38', '39', '40', '41']), ('کفش پاشنه\u200cدار مدل Elegant Heel', 'ALDO', 'women', 'کفش پاشنه\u200cدار', 'کفش زنانه', 6850000, 'چرم مصنوعی', 'لاستیکی', 'ساده', 'مجلسی', 10, ['مشکی', 'کرم', 'زرشکی'], ['36', '37', '38', '39', '40', '41']), ('نیم\u200cبوت روزمره مدل Urban Boot', 'Timberland', 'unisex', 'نیم\u200cبوت', 'بوت و طبیعت\u200cگردی', 9850000, 'چرم مصنوعی', 'لاستیکی آج\u200cدار', 'بندی', 'روزمره و پاییزه', 11, ['قهوه\u200cای', 'مشکی', 'عسلی'], ['39', '40', '41', '42', '43', '44', '45']), ('کفش کوه\u200cپیمایی مدل Trail Grip', 'Salomon', 'unisex', 'کوه\u200cپیمایی', 'بوت و طبیعت\u200cگردی', 11250000, 'مش و مواد مقاوم', 'لاستیکی آج\u200cدار', 'بندی', 'طبیعت\u200cگردی', 12, ['خاکی', 'مشکی', 'زیتونی'], ['39', '40', '41', '42', '43', '44', '45']), ('کفش راحتی مدل Easy Slip', 'Skechers', 'unisex', 'کفش بدون بند', 'پیاده\u200cروی و راحتی', 6250000, 'پارچه کشسان', 'فوم', 'کشسان', 'روزمره و پیاده\u200cروی', 13, ['مشکی', 'سرمه\u200cای', 'طوسی', 'ذغالی'], ['37', '38', '39', '40', '41', '42', '43', '44', '45']), ('کتانی بچگانه مدل Color Pop', 'Skechers', 'kids', 'کتانی بچگانه', 'کفش بچگانه', 3950000, 'پارچه و مواد مصنوعی', 'فوم و لاستیک', 'چسبی و بندی', 'مدرسه و بازی', 14, ['سرمه\u200cای-قرمز', 'مشکی', 'سفید', 'صورتی'], ['28', '29', '30', '31', '32', '33', '34', '35']), ('صندل راحتی مدل Sand Comfort', 'Puma', 'women', 'صندل', 'صندل و دمپایی', 3250000, 'مواد مصنوعی', 'EVA', 'چسبی', 'تابستان و روزمره', 15, ['کرم', 'مشکی', 'قهوه\u200cای'], ['36', '37', '38', '39', '40', '41']), ('صندل اسپرت مدل Outdoor Sandal', 'Adidas', 'unisex', 'صندل اسپرت', 'صندل و دمپایی', 3650000, 'مواد مصنوعی', 'لاستیکی', 'چسبی', 'سفر و روزمره', 16, ['مشکی', 'خاکی', 'سرمه\u200cای'], ['38', '39', '40', '41', '42', '43', '44', '45']), ('کتانی ساق\u200cدار مدل Canvas High', 'Nike', 'unisex', 'کتانی ساق\u200cدار', 'کتانی و رانینگ', 5650000, 'برزنت', 'لاستیکی', 'بندی', 'روزمره', 17, ['سفید', 'مشکی', 'سرمه\u200cای', 'قرمز'], ['36', '37', '38', '39', '40', '41', '42', '43', '44']), ('کفش طبیعت\u200cگردی مدل Green Trek', 'ASICS', 'unisex', 'طبیعت\u200cگردی', 'بوت و طبیعت\u200cگردی', 10500000, 'مش و مواد مصنوعی', 'لاستیکی آج\u200cدار', 'بندی', 'طبیعت\u200cگردی و سفر', 18, ['زیتونی', 'مشکی', 'خاکی'], ['39', '40', '41', '42', '43', '44', '45']), ('کتانی روزمره مدل Pure White', 'Salomon', 'unisex', 'کتانی روزمره', 'کتانی و رانینگ', 5950000, 'چرم مصنوعی', 'لاستیکی', 'بندی', 'روزمره', 19, ['سفید', 'کرم', 'مشکی', 'طوسی'], ['37', '38', '39', '40', '41', '42', '43', '44', '45']), ('بوت زمستانی مدل Heritage', 'Timberland', 'unisex', 'بوت زمستانی', 'بوت و طبیعت\u200cگردی', 10850000, 'چرم مصنوعی و آستر گرم', 'لاستیکی آج\u200cدار', 'بندی', 'زمستان و فضای باز', 20, ['قهوه\u200cای', 'مشکی', 'عسلی'], ['39', '40', '41', '42', '43', '44', '45'])]

class Command(BaseCommand):
    help = "Install exactly 20 active NOVA shoe models from 10 brands, with local photos, colors and sizes."

    @transaction.atomic
    def handle(self, *args, **options):
        # Preserve historical orders and product references; hide the old catalogue.
        Product.objects.filter(is_active=True).update(is_active=False)
        Product.objects.filter(is_active=False).update(is_featured=False, is_editor_pick=False)

        active_ids = []
        variant_total = 0
        for number, row in enumerate(CATALOGUE, start=1):
            (name, brand, gender, shoe_type, category_name, price, material,
             sole_material, closure, occasion, image_no, colors, sizes) = row
            sku = f"NOVA-20-{number:03d}"
            category, _ = Category.objects.get_or_create(name=category_name)
            product, created = Product.objects.update_or_create(
                sku=sku,
                defaults={
                    "name": name, "brand": brand, "gender": gender,
                    "shoe_type": shoe_type, "price": price,
                    "cost_price": round(price * 0.68),
                    "compare_price": round(price * 1.10),
                    "material": material, "sole_material": sole_material,
                    "closure_type": closure,
                    "fit_type": "قالب استاندارد؛ انتخاب سایز با جدول راهنمای فروشگاه",
                    "occasion": occasion,
                    "care_instructions": "با دستمال نرم تمیز شود و از حرارت مستقیم دور بماند.",
                    "warranty": "شرایط ضمانت هنگام عرضه توسط فروشنده درج شود",
                    "descriptions": (
                        f"{name} از برند {brand}. مناسب برای {occasion}. "
                        "این مدل بخشی از کاتالوگ نمایشی NOVA است؛ قیمت نمونه‌ای است "
                        "و پیش از فروش واقعی باید با تأمین‌کننده تطبیق داده شود. "
                        "تصویر محصول، تصویر کاتالوگیِ تولیدشده برای نمایش سایت است."
                    ),
                    "is_active": True,
                    "is_featured": number in (1, 4, 7, 12, 17),
                    "is_editor_pick": number in (2, 6, 11, 18),
                    "external_image_url": "",
                    "specifications": {
                        "catalogue": "NOVA-20",
                        "price_note": "sample_toman_not_live_quote",
                        "image_note": "original_illustrative_catalog_visual_not_manufacturer_photo",
                        "brand_authenticity": "not_verified_by_supplier",
                    },
                },
            )
            product.category.set([category])
            image_name = f"images/catalogue/nova-{image_no:02d}.webp"
            product.image.name = image_name
            product.external_image_url = ""
            product.save(update_fields=["image", "external_image_url"])

            # Replace any stale remote gallery rows with one guaranteed local image.
            ProductImage.objects.filter(product=product).delete()
            ProductImage.objects.create(
                product=product, image=image_name, image_url="",
                alt_text=f"نمای اصلی کاتالوگی {name}", color=colors[0],
                position=0, is_primary=True,
            )
            angle_image_name = f"images/catalogue/nova-{image_no:02d}-angle2.webp"
            ProductImage.objects.create(
                product=product, image=angle_image_name, image_url="",
                alt_text=f"نمای دوم از زاویه متفاوت {name}", color=colors[0],
                position=1, is_primary=False,
            )

            # Keep only the selected size/color combinations for each model.
            ProductVariant.objects.filter(product=product).update(is_active=False)
            for color_index, color in enumerate(colors):
                for size in sizes:
                    ProductVariant.objects.update_or_create(
                        product=product, color=color, size=size,
                        defaults={
                            "stock": 3 + ((number + color_index + int(size)) % 6),
                            "sku": f"{sku}-{color_index + 1:02d}-{size}",
                            "is_active": True,
                        },
                    )
                    variant_total += 1
            active_ids.append(product.pk)

        # Remove categories no longer attached to any active product.
        Category.objects.exclude(product__is_active=True).delete()

        active_count = Product.objects.filter(is_active=True).count()
        brand_count = Product.objects.filter(is_active=True).values("brand").distinct().count()
        image_count = Product.objects.filter(is_active=True).exclude(image="").count()
        self.stdout.write(self.style.SUCCESS(
            f"کاتالوگ آماده شد: {active_count} محصول فعال، {brand_count} برند، "
            f"{variant_total} تنوع رنگ/سایز و {image_count} تصویر محلی."
        ))
        if active_count != 20 or brand_count != 10 or image_count != 20:
            self.stdout.write(self.style.WARNING("تعدادها با مقدار هدف برابر نیست؛ وضعیت دیتابیس را بررسی کنید."))
